#!/usr/bin/env python3
"""Reconcile Technitium DNS zones, records, and cluster catalog membership."""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


class TechnitiumApiError(RuntimeError):
    """Raised when the Technitium HTTP API returns an error status."""


def api_call(ui_port, path, params=None, method="POST", timeout=30):
    """Call the local Technitium HTTP API and return the decoded JSON payload."""
    base_url = f"http://127.0.0.1:{ui_port}{path}"
    encoded = urllib.parse.urlencode(params or {})

    if method == "GET":
        url = f"{base_url}?{encoded}" if encoded else base_url
        req = urllib.request.Request(url, method="GET")
    else:
        req = urllib.request.Request(
            base_url,
            data=encoded.encode("utf-8"),
            method=method,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise TechnitiumApiError(f"Request to {path} failed: {exc}") from exc

    if payload.get("status") == "error":
        raise TechnitiumApiError(payload.get("errorMessage") or f"API error on {path}")
    return payload


def extract_rdata_value(record):
    """Extract the normalized primary value from a Technitium record's rData."""
    rdata = record.get("rData") or {}
    for field in ("ipAddress", "cname", "forwarder", "ptrName", "text"):
        val = rdata.get(field)
        if val is not None:
            return str(val)
    return ""


def record_key(fqdn, rtype, value, ttl):
    """Build a canonical key 'fqdn|type|value|ttl' for idempotency checks.

    Technitium always stores FWD records with TTL 0 regardless of the TTL
    passed to /api/zones/records/add, so normalize FWD TTL to 0.
    """
    rtype_l = rtype.lower()
    norm_ttl = 0 if rtype_l == "fwd" else int(ttl)
    norm_val = str(value).rstrip(".").lower()
    return f"{fqdn.lower()}|{rtype_l}|{norm_val}|{norm_ttl}"


def create_secondary_with_retry(ui_port, params, retries=6, delay=5):
    """Create a secondary zone, tolerating already-existing zones and transient errors."""
    for attempt in range(retries):
        try:
            api_call(ui_port, "/api/zones/create", params, method="POST")
            return True
        except TechnitiumApiError as exc:
            msg = str(exc)
            if "Zone already exists" in msg:
                return False
            if attempt == retries - 1:
                raise
            time.sleep(delay)
    return False


def reconcile_primary(cfg, token, result):
    """Create zones, sync zone options, add missing records, and enroll catalog."""
    ui_port = cfg["ui_port"]
    zones = cfg.get("zones") or []
    auto_a_records = cfg.get("auto_a_records") or []
    cluster_enabled = bool(cfg.get("cluster_enabled"))
    cluster_domain = cfg.get("cluster_domain") or ""
    secondary_ip = cfg.get("secondary_node_ip") or ""
    check_mode = bool(cfg.get("check_mode"))
    catalog_name = f"cluster-catalog.{cluster_domain}" if cluster_enabled else ""

    all_zones = api_call(ui_port, "/api/zones/list", {"token": token}, method="GET")["response"]["zones"]
    existing_zones = {z["name"].lower(): z for z in all_zones}

    for zone in zones:
        zname = zone["name"]
        ztype = zone["primary_type"]
        if zname.lower() not in existing_zones:
            result["zones_created"].append(f"{zname} ({ztype})")
            if not check_mode:
                params = {"token": token, "zone": zname, "type": ztype}
                if "forwarder" in zone and zone["forwarder"]:
                    fwd = zone["forwarder"]
                    params["forwarder"] = fwd if isinstance(fwd, str) else fwd[0]
                if "dnssec_validation" in zone:
                    params["dnssecValidation"] = str(zone["dnssec_validation"]).lower()
                if cluster_enabled and ztype in ("Primary", "Forwarder", "Stub"):
                    params["catalog"] = catalog_name
                try:
                    api_call(ui_port, "/api/zones/create", params, method="POST")
                except TechnitiumApiError as exc:
                    if "Zone already exists" not in str(exc):
                        raise

    if not cluster_enabled and secondary_ip:
        for zone in zones:
            zname = zone["name"]
            if check_mode and zname.lower() not in existing_zones:
                result["options_updated"].append(zname)
                continue
            opts = api_call(
                ui_port,
                "/api/zones/options/get",
                {"token": token, "zone": zname},
                method="GET",
            )["response"]
            needs_update = (
                opts.get("zoneTransfer") != "UseSpecifiedNetworkACL"
                or opts.get("zoneTransferNetworkACL", []) != [secondary_ip]
                or opts.get("notify") != "SpecifiedNameServers"
                or opts.get("notifyNameServers", []) != [secondary_ip]
            )
            if needs_update:
                result["options_updated"].append(zname)
                if not check_mode:
                    api_call(
                        ui_port,
                        "/api/zones/options/set",
                        {
                            "token": token,
                            "zone": zname,
                            "zoneTransfer": "UseSpecifiedNetworkACL",
                            "zoneTransferNetworkACL": secondary_ip,
                            "notify": "SpecifiedNameServers",
                            "notifyNameServers": secondary_ip,
                        },
                        method="POST",
                    )

    existing_keys = set()
    for zone in zones:
        zname = zone["name"]
        if check_mode and zname.lower() not in existing_zones:
            continue
        rresp = api_call(
            ui_port,
            "/api/zones/records/get",
            {"token": token, "domain": zname, "zone": zname, "listZone": "true"},
            method="GET",
        )
        for rec in rresp.get("response", {}).get("records", []):
            existing_keys.add(
                record_key(rec["name"], rec["type"], extract_rdata_value(rec), rec.get("ttl", 0))
            )

    desired = []
    for zone in zones:
        zname = zone["name"]
        for rec in zone.get("records") or []:
            rname = rec["name"]
            fqdn = zname if rname == "@" else f"{rname}.{zname}"
            desired.append((zname, fqdn, rec["type"], str(rec["value"]), rec.get("ttl", 3600)))

    for auto_rec in auto_a_records:
        zname = auto_rec["zone"]
        fqdn = f'{auto_rec["name"]}.{zname}'
        desired.append((zname, fqdn, "A", str(auto_rec["ip"]), 3600))

    for zname, fqdn, rtype, val, ttl in desired:
        key = record_key(fqdn, rtype, val, ttl)
        if key in existing_keys:
            continue
        result["records_added"].append(f"{fqdn} {rtype} {val}")
        existing_keys.add(key)
        if check_mode:
            continue
        params = {
            "token": token,
            "zone": zname,
            "domain": fqdn,
            "type": rtype,
            "ttl": ttl,
            "overwrite": "true",
        }
        if rtype == "A":
            params.update({"ipAddress": val, "ptr": "true", "createPtrZone": "true"})
        elif rtype == "CNAME":
            params["cname"] = val
        elif rtype == "FWD":
            params["forwarder"] = val
        elif rtype == "PTR":
            params["ptrName"] = val
        elif rtype == "TXT":
            params["text"] = val
        else:
            raise TechnitiumApiError(f"Unsupported record type: {rtype}")
        api_call(ui_port, "/api/zones/records/add", params, method="POST")

    if cluster_enabled:
        if not check_mode:
            all_zones = api_call(ui_port, "/api/zones/list", {"token": token}, method="GET")["response"]["zones"]
        for zone in all_zones:
            if (
                zone.get("type") in ("Primary", "Forwarder")
                and not zone.get("internal", False)
                and zone["name"] != cluster_domain
                and (zone.get("catalog") or "") != catalog_name
            ):
                result["catalog_enrolled"].append(zone["name"])
                if not check_mode:
                    api_call(
                        ui_port,
                        "/api/zones/options/set",
                        {"token": token, "zone": zone["name"], "catalog": catalog_name},
                        method="POST",
                    )


def reconcile_secondary(cfg, token, result):
    """Migrate legacy secondary zones in cluster mode or sync them in standalone mode."""
    ui_port = cfg["ui_port"]
    zones = cfg.get("zones") or []
    primary_zones = cfg.get("primary_zones") or []
    cluster_enabled = bool(cfg.get("cluster_enabled"))
    cluster_domain = cfg.get("cluster_domain") or ""
    primary_ip = cfg.get("primary_node_ip") or ""
    check_mode = bool(cfg.get("check_mode"))
    catalog_name = f"cluster-catalog.{cluster_domain}" if cluster_enabled else ""

    sec_zones = api_call(ui_port, "/api/zones/list", {"token": token}, method="GET")["response"]["zones"]
    sec_by_name = {z["name"].lower(): z for z in sec_zones}

    if cluster_enabled:
        primary_names = {
            pz["name"]
            for pz in primary_zones
            if pz.get("type") in ("Primary", "Forwarder")
            and not pz.get("internal", False)
            and pz["name"] != cluster_domain
        }
        for sz in sec_zones:
            if (
                sz.get("type") in ("Secondary", "SecondaryForwarder")
                and not sz.get("internal", False)
                and (sz.get("catalog") or "") != catalog_name
                and sz["name"] in primary_names
            ):
                result["legacy_deleted"].append(sz["name"])
                if not check_mode:
                    api_call(ui_port, "/api/zones/delete", {"token": token, "zone": sz["name"]}, method="POST")
        if result["legacy_deleted"] and not check_mode:
            api_call(ui_port, "/api/zones/resync", {"token": token, "zone": catalog_name}, method="POST")
            result["zones_resynced"].append(catalog_name)
        return

    created_names = set()
    for zone in zones:
        zname = zone["name"]
        ztype = zone["secondary_type"]
        if zname.lower() not in sec_by_name:
            result["zones_created"].append(f"{zname} ({ztype})")
            created_names.add(zname.lower())
            if not check_mode:
                params = {"token": token, "zone": zname, "type": ztype}
                if ztype in ("Secondary", "SecondaryForwarder", "Stub"):
                    pns = zone.get("primary_nameservers") or [primary_ip]
                    params["primaryNameServerAddresses"] = ",".join(pns)
                if "forwarder" in zone and zone["forwarder"]:
                    fwd = zone["forwarder"]
                    params["forwarder"] = fwd if isinstance(fwd, str) else fwd[0]
                if "dnssec_validation" in zone:
                    params["dnssecValidation"] = str(zone["dnssec_validation"]).lower()
                create_secondary_with_retry(ui_port, params)

    for pz in primary_zones:
        if pz.get("type") == "Primary" and not pz.get("internal", False):
            pname = pz["name"]
            if pname.lower() not in sec_by_name and pname.lower() not in created_names:
                result["zones_created"].append(f"{pname} (Secondary)")
                if not check_mode:
                    create_secondary_with_retry(
                        ui_port,
                        {
                            "token": token,
                            "zone": pname,
                            "type": "Secondary",
                            "primaryNameServerAddresses": primary_ip,
                        },
                    )
            if not check_mode:
                api_call(ui_port, "/api/zones/resync", {"token": token, "zone": pname}, method="POST")
                result["zones_resynced"].append(pname)


def main():
    cfg = json.load(sys.stdin)
    ui_port = cfg["ui_port"]
    token = api_call(
        ui_port,
        "/api/user/login",
        {"user": "admin", "pass": cfg["admin_password"]},
        method="GET",
    )["token"]

    result = {
        "changed": False,
        "zones_created": [],
        "records_added": [],
        "catalog_enrolled": [],
        "legacy_deleted": [],
        "options_updated": [],
        "zones_resynced": [],
    }

    if cfg.get("is_primary"):
        reconcile_primary(cfg, token, result)
    else:
        reconcile_secondary(cfg, token, result)

    result["changed"] = any(
        result[key]
        for key in ("zones_created", "records_added", "catalog_enrolled", "legacy_deleted", "options_updated")
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
