import json, os, pathlib, shutil, subprocess, urllib.parse, urllib.request

API = "https://api.gumroad.com/v2"


def _api(method, path, token, fields):
    pairs = [("access_token", token)]
    for k, v in fields.items():
        pairs += [(f"{k}[]", x) for x in v] if isinstance(v, list) else [(k, v)]
    req = urllib.request.Request(API + path, data=urllib.parse.urlencode(pairs).encode(), method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _gate(path):
    p = pathlib.Path(path)
    return p.exists() and "TODO" not in p.read_text(encoding="utf-8")


def _upsert(cfg, g, token, p, version):
    known = g.setdefault("products", {}).setdefault(p["key"], {})
    pid = (os.environ.get("GUMROAD_PRODUCT_ID") if p["key"] == "full" else None) or known.get("id")
    fields = {"name": p["name"], "description": p["description_html"], "price": p["price_cents"]}
    if pid:
        _api("PUT", f"/products/{pid}", token, fields)
    else:
        res = _api("POST", "/products", token, {**fields, "price_currency_type": cfg["pricing"]["currency"], "tags": cfg["product"]["tags"]})
        prod = res["product"]
        pid = prod["id"]
        known["url"] = prod.get("short_url") or known.get("url")
    known["id"] = pid
    if known.get("version") == version:
        return f"{p['key']}: already uploaded"
    if not shutil.which("gumroad"):
        return f"{p['key']}: updated, gumroad CLI not found so file not uploaded (failed)"
    r = subprocess.run(["gumroad", "products", "update", pid, "--file", p["zip"]], capture_output=True, text=True)
    if r.returncode != 0:
        return f"{p['key']}: file upload failed: {r.stderr.strip()[:200]}"
    known["version"] = version
    return f"{p['key']}: published"


def publish(cfg, store, out_root="release"):
    token = os.environ.get("GUMROAD_ACCESS_TOKEN")
    latest_p = pathlib.Path(out_root) / "LATEST.json"
    if not latest_p.exists():
        return "skipped: no release built"
    latest = json.loads(latest_p.read_text(encoding="utf-8"))
    msgs = []
    g = store.state.setdefault("gumroad", {})
    if not token:
        msgs.append("gumroad skipped: GUMROAD_ACCESS_TOKEN not set")
    elif not _gate("LICENSE_TERMS.md"):
        msgs.append("gumroad blocked: replace LICENSE_TERMS.md (still contains TODO)")
    else:
        for p in latest["products"]:
            if p["role"] == "sample" and not _gate("SAMPLE_TERMS.md"):
                msgs.append("sample: blocked: replace SAMPLE_TERMS.md (still contains TODO)")
                continue
            try:
                msgs.append(_upsert(cfg, g, token, p, latest["version"]))
            except Exception as e:
                msgs.append(f"{p['key']}: failed: {e}")
    msgs.append(publish_hf(cfg, store, latest))
    store.save()
    return "\n".join(msgs)


def publish_hf(cfg, store, latest):
    token, rid = os.environ.get("HF_TOKEN"), (cfg.get("hf") or {}).get("repo_id")
    if not token or not rid:
        return "hf skipped: HF_TOKEN or hf.repo_id not set"
    if not _gate("SAMPLE_TERMS.md"):
        return "hf blocked: replace SAMPLE_TERMS.md (still contains TODO)"
    smp = next((p for p in latest["products"] if p["role"] == "sample"), None)
    if not smp:
        return "hf skipped: no sample product in this release"
    try:
        from huggingface_hub import HfApi
        out = pathlib.Path("release") / "hf_sample"
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(smp["dir"], out)
        full_url = (store.state.get("gumroad", {}).get("products", {}).get("full", {}) or {}).get("url")
        hf = cfg["hf"]
        card = (f"---\nlicense: {hf['license']}\nlicense_name: {hf['license_name']}\npretty_name: {cfg['product']['name']} (sample)\n"
                "language:\n- en\ntask_categories:\n- question-answering\ntags:\n" + "".join(f"- {t}\n" for t in cfg["product"]["tags"]) +
                f"---\n\n# {cfg['product']['name']} - free sample\n\nVersion {latest['version']}. See DATASHEET.md and SAMPLE_TERMS.md.\n"
                + (f"\nFull dataset: {full_url}\n" if full_url else ""))
        (out / "README.md").write_text(card, encoding="utf-8")
        api = HfApi(token=token)
        api.create_repo(rid, repo_type="dataset", exist_ok=True)
        api.upload_folder(folder_path=str(out), repo_id=rid, repo_type="dataset", commit_message=f"sample {latest['version']}")
        return f"hf published: https://huggingface.co/datasets/{rid}"
    except Exception as e:
        return f"hf failed: {e}"
