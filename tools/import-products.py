#!/usr/bin/env python3
"""Krijon ora në dyqan nga një skedar JSON dhe ngarkon fotot përmes API-t të adminit.

Përdorim:
  python3 tools/import-products.py --manifest ~/Desktop/watches/ready/produktet.json --dry-run
  python3 tools/import-products.py --manifest ~/Desktop/watches/ready/produktet.json --url https://amewatches.com
  python3 tools/import-products.py --hide-without-photos --url https://amewatches.com   (fsheh orët pa foto)
  python3 tools/import-products.py --sold-out-except ~/Desktop/watches/ready/casio_ne_stok.txt --url https://amewatches.com --dry-run

Fjalëkalimi i adminit kërkohet në terminal (nuk shfaqet dhe nuk ruhet).
Variabla AME_ADMIN_PASSWORD përdoret vetëm për prova automatike lokale.
Një orë që ekziston tashmë (i njëjti kod modeli) kalohet, kështu nuk krijohen dyfish.

Modaliteti --update plotëson ora që ekzistojnë tashmë: ndryshon vetëm emrin, përshkrimin, madhësinë e kasës,
rezistencën, mekanizmin, gjininë, llojin dhe kategorinë. Çmimi, stoku, "e dukshme" dhe fotot nuk preken kurrë.
"""
import argparse
import getpass
import json
import re
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

SHOP_EMAIL = "ame.accessories.ks@gmail.com"


def call(base, method, path, token=None, body=None, data=None, content_type="application/json"):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        data = json.dumps(body).encode()
    if data is not None:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            text = response.read().decode()
            return response.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as error:
        text = error.read().decode(errors="replace")
        try:
            return error.code, json.loads(text)
        except ValueError:
            return error.code, text[:300]


def multipart(paths):
    boundary = uuid.uuid4().hex
    chunks = []
    for path in paths:
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        chunks.append(
            (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{os.path.basename(path)}"\r\n'
             f"Content-Type: {mime}\r\n\r\n").encode())
        with open(path, "rb") as file:
            chunks.append(file.read())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def message(response):
    if isinstance(response, dict):
        if response.get("message"):
            return response["message"]
        if isinstance(response.get("errors"), dict):
            return " ".join(m for items in response["errors"].values() for m in items)
    return str(response)


EDITABLE = ["name", "description", "caseSizeMm", "waterResistance", "movement", "gender", "type", "isActive"]


def ensure_categories(base, token, wanted, brands):
    """Krijon kategoritë e skedarit ("categories": [{"name", "brand"}]) nëse mungojnë."""
    existing = call(base, "GET", "/api/admin/categories", token)[1]
    names = {c["name"].strip().lower() for c in existing}
    for c in wanted:
        if c["name"].strip().lower() in names:
            continue
        status, result = call(base, "POST", "/api/admin/categories", token,
                              body={"name": c["name"], "brandId": brands[c["brand"]]})
        print(f"  kategori e re  {c['name']}" if status == 201 else f"  GABIM kategoria {c['name']}: {message(result)}")
    return {c["slug"]: c["id"] for c in call(base, "GET", "/api/admin/categories", token)[1]}


def product_body(current, **changes):
    """Të dhënat e plota të orës për PUT, që të mos humbasë asgjë (as SALE)."""
    body = {k: current.get(k) for k in ("name", "modelCode", "brandId", "categoryId", "price", "stock",
            "gender", "type", "caseSizeMm", "waterResistance", "movement", "description", "isActive", "oldPrice")}
    body.update(changes)
    return body


def normalize_code(code):
    """Kodi pa prapashtesat e dyqanit (DF, UDF, ER…) dhe pa V-në fundore, për krahasim."""
    code = re.sub(r"(UDF|VDF|WDF|DF|DR|ER|EF|MQ|DG)$", "", code.strip().upper())
    return code.rstrip("V") if len(code) > 6 else code


def admin_products(base, token, query=""):
    items, page = [], 1
    while True:
        _, data = call(base, "GET", f"/api/admin/products?pageSize=100&page={page}{query}", token)
        items += data["items"]
        if page * data["pageSize"] >= data["totalCount"]:
            return items
        page += 1


def sold_out_except(base, token, keep_file, brand_slug, dry_run):
    """Bën stok 0 çdo orë të brendit që nuk është në listën e kodeve në stok."""
    with open(os.path.expanduser(keep_file), encoding="utf-8") as file:
        keep = {normalize_code(line) for line in file if line.strip() and not line.startswith("#")}
    brands = {b["slug"]: b["name"] for b in call(base, "GET", "/api/brands")[1]}
    if brand_slug not in brands:
        sys.exit(f"Brendi '{brand_slug}' nuk ekziston.")
    targets = [item for item in admin_products(base, token)
               if item["brand"] == brands[brand_slug] and item["stock"] > 0
               and normalize_code(item["modelCode"]) not in keep]
    print(f"{len(keep)} kode në stok. {len(targets)} ora {brands[brand_slug]} do të bëhen sold out (stok 0):")
    for item in targets:
        state = "e dukshme" if item["isActive"] else "e fshehur"
        print(f'  {item["modelCode"]:<16} {item["name"]:<44} stok {item["stock"]}, {state}')
    if dry_run:
        print("(provë: asgjë nuk u ndryshua)")
        return
    failed = []
    for item in targets:
        _, current = call(base, "GET", f"/api/admin/products/{item['id']}", token)
        status, result = call(base, "PUT", f"/api/admin/products/{item['id']}", token, body=product_body(current, stock=0))
        if status != 200:
            failed.append(f"{item['modelCode']}: ({status}) {message(result)}")
    print(f"\nU bënë sold out: {len(targets) - len(failed)}   Dështuan: {len(failed)}")
    for line in failed:
        print("  GABIM", line)
    sys.exit(1 if failed else 0)


def hide_without_photos(base, token, dry_run):
    """Fsheh nga dyqani çdo orë aktive që nuk ka asnjë foto."""
    targets, page = [], 1
    while True:
        _, data = call(base, "GET", f"/api/admin/products?isActive=true&pageSize=100&page={page}", token)
        targets += [item for item in data["items"] if not item.get("imageUrl")]
        if page * data["pageSize"] >= data["totalCount"]:
            break
        page += 1
    print(f"{len(targets)} ora aktive pa foto:")
    for item in targets:
        print(f'  {item["modelCode"]:<16} {item["name"]}')
    if dry_run:
        print("(provë: asgjë nuk u ndryshua)")
        return
    failed = []
    for item in targets:
        _, current = call(base, "GET", f"/api/admin/products/{item['id']}", token)
        status, result = call(base, "PUT", f"/api/admin/products/{item['id']}", token, body=product_body(current, isActive=False))
        if status != 200:
            failed.append(f"{item['modelCode']}: ({status}) {message(result)}")
    print(f"\nU fshehën: {len(targets) - len(failed)}   Dështuan: {len(failed)}")
    for line in failed:
        print("  GABIM", line)
    sys.exit(1 if failed else 0)


def update_existing(base, token, products, categories):
    updated, missing, failed = [], [], []
    for p in products:
        code = p["modelCode"]
        _, found = call(base, "GET", "/api/admin/products?search=" + urllib.parse.quote(code), token)
        match = next((item for item in found["items"] if item["modelCode"] == code), None)
        if match is None:
            missing.append(code)
            print(f"  nuk ekziston  {code}")
            continue
        _, current = call(base, "GET", f"/api/admin/products/{match['id']}", token)
        body = product_body(current)  # përfshin edhe oldPrice, që përditësimi të mos e heqë SALE-n
        changes = []
        for field in EDITABLE:
            if field in p and body[field] != p[field]:
                changes.append(field)
                body[field] = p[field]
        if p.get("category"):
            if p["category"] not in categories:
                failed.append(f"{code}: kategoria '{p['category']}' nuk ekziston")
                continue
            if body["categoryId"] != categories[p["category"]]:
                changes.append("category")
                body["categoryId"] = categories[p["category"]]
        if not changes:
            print(f"  pa ndryshim   {code}")
            continue
        status, result = call(base, "PUT", f"/api/admin/products/{match['id']}", token, body=body)
        if status != 200:
            failed.append(f"{code}: përditësimi dështoi ({status}): {message(result)}")
            continue
        updated.append(code)
        print(f"  përditësuar   {code}: {', '.join(changes)}")
    print(f"\nPërditësuar: {len(updated)}   Nuk ekzistojnë: {len(missing)}   Dështuar: {len(failed)}")
    for line in failed:
        print("  GABIM", line)
    sys.exit(1 if failed else 0)


def login(base, email):
    password = os.environ.get("AME_ADMIN_PASSWORD") or getpass.getpass(f"Fjalëkalimi i adminit ({email}): ")
    status, result = call(base, "POST", "/api/auth/login", body={"email": email, "password": password})
    if status != 200:
        sys.exit(f"Hyrja dështoi ({status}): {message(result)}")
    return result["token"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest")
    parser.add_argument("--url", default="http://localhost:5260", help="adresa e dyqanit, p.sh. https://amewatches.com")
    parser.add_argument("--email", default=SHOP_EMAIL)
    parser.add_argument("--update", action="store_true", help="plotëson ora ekzistuese (pa prekur çmimin, stokun, fotot)")
    parser.add_argument("--sold-out-except", metavar="SKEDARI", help="bën stok 0 çdo orë të brendit që nuk është në këtë listë kodesh")
    parser.add_argument("--brand", default="casio", help="brendi për --sold-out-except (slug, p.sh. casio)")
    parser.add_argument("--hide-without-photos", action="store_true", help="fsheh nga dyqani orët aktive pa asnjë foto")
    parser.add_argument("--dry-run", action="store_true", help="tregon planin pa u lidhur me dyqanin")
    args = parser.parse_args()
    if args.sold_out_except:
        base = args.url.rstrip("/")
        token = login(base, args.email)
        sold_out_except(base, token, args.sold_out_except, args.brand, args.dry_run)
        return
    if args.hide_without_photos:
        base = args.url.rstrip("/")
        token = login(base, args.email)
        hide_without_photos(base, token, args.dry_run)
        return
    if not args.manifest:
        parser.error("duhet --manifest (ose --hide-without-photos)")

    manifest = os.path.abspath(os.path.expanduser(args.manifest))
    root = os.path.dirname(manifest)
    with open(manifest, encoding="utf-8") as file:
        data = json.load(file)
    products = data["products"]
    wanted_categories = data.get("categories", [])

    problems = []
    for product in products:
        for image in ([] if args.update else product.get("images", [])):
            if not os.path.isfile(os.path.join(root, image)):
                problems.append(f'{product["modelCode"]}: mungon fotoja {image}')
    if problems:
        sys.exit("Gabime te skedari:\n  " + "\n  ".join(problems))

    if args.update:
        print(f"{len(products)} ora për t'u plotësuar (çmimi, stoku, fotot dhe 'e dukshme' nuk preken):")
        for p in products:
            print(f'  {p["modelCode"]:<16} {p.get("name", "-"):<26} {p.get("gender", "-"):<7} kasa={p.get("caseSizeMm")} uji={p.get("waterResistance")} kat={p.get("category") or "-"}')
    else:
        print(f"{len(products)} ora, {sum(len(p['images']) for p in products)} foto:")
        for p in products:
            state = "e dukshme" if p["isActive"] else "e fshehur"
            sale = f' (ishte {p["oldPrice"]} €)' if p.get("oldPrice") else ""
            print(f'  {p["modelCode"]:<16} {p["name"]:<34} {p["price"]:>6} €{sale:<14}  {p["category"] or "-":<26} {len(p["images"])} foto, {state}')
    if args.dry_run:
        print("(provë: nuk u krijua asgjë)")
        return

    base = args.url.rstrip("/")
    token = login(base, args.email)

    brands = {b["slug"]: b["id"] for b in call(base, "GET", "/api/brands")[1]}
    categories = ensure_categories(base, token, wanted_categories, brands)

    if args.update:
        update_existing(base, token, products, categories)
        return

    created, skipped, failed = [], [], []
    for p in products:
        code = p["modelCode"]
        _, found = call(base, "GET", "/api/admin/products?search=" + urllib.parse.quote(code), token)
        if any(item["modelCode"] == code for item in found["items"]):
            skipped.append(code)
            print(f"  kalohet   {code} (ekziston tashmë)")
            continue
        if p["brand"] not in brands:
            failed.append(f"{code}: brendi '{p['brand']}' nuk ekziston")
            continue
        if p["category"] and p["category"] not in categories:
            failed.append(f"{code}: kategoria '{p['category']}' nuk ekziston")
            continue

        body = {
            "name": p["name"], "modelCode": code, "brandId": brands[p["brand"]],
            "categoryId": categories.get(p["category"]), "price": p["price"], "stock": p["stock"],
            "gender": p["gender"], "type": p["type"], "caseSizeMm": p.get("caseSizeMm"),
            "waterResistance": p.get("waterResistance"), "movement": p.get("movement"),
            "description": p.get("description"), "isActive": p["isActive"],
            "oldPrice": p.get("oldPrice"),
        }
        status, result = call(base, "POST", "/api/admin/products", token, body=body)
        if status != 201:
            failed.append(f"{code}: krijimi dështoi ({status}): {message(result)}")
            continue

        paths = [os.path.join(root, image) for image in p["images"]]
        if not paths:
            created.append(code)
            print(f"  krijuar   {code} (pa foto)")
            continue
        data, content_type = multipart(paths)
        status, uploaded = call(base, "POST", f"/api/admin/products/{result['id']}/images", token, data=data, content_type=content_type)
        if status != 200:
            failed.append(f"{code}: ora u krijua (id {result['id']}) por fotot dështuan ({status}): {message(uploaded)}")
            continue
        created.append(code)
        print(f"  krijuar   {code} ({len(paths)} foto)")

    print(f"\nKrijuar: {len(created)}   Kaluar: {len(skipped)}   Dështuar: {len(failed)}")
    for line in failed:
        print("  GABIM", line)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
