#!/usr/bin/env python3
"""Generate the P52 SAMPLE messy knowledge base (seed 52).

Gujranwala HomeCart Online is a fictional Pakistani e-commerce
company. Every document, email, phone number, CNIC-like number
and order id here is invented SAMPLE data, planted on purpose so
the preparation pipeline in src/analysis.py can be scored
against known defects (data/raw/planted_defects_SAMPLE.csv).

Corpus: base help articles / product FAQs / support macros /
policy docs, plus planted exact duplicates, near-duplicates,
stale older versions, empty/stub docs, HTML/encoding junk,
missing metadata, planted PII, and mixed English / Roman Urdu /
Urdu-script documents.

Run: python3 src/generate_data.py
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SEED = 52
COMPANY = "Gujranwala HomeCart Online"

PRODUCTS = [
    "inverter air conditioner", "ceiling fan", "water dispenser",
    "LED television", "smartphone", "laptop", "washing machine",
    "refrigerator", "microwave oven", "air fryer", "electric kettle",
    "UPS inverter", "solar panel kit", "petrol generator",
    "motorcycle helmet", "cricket bat", "school bag",
    "running shoes", "winter jacket", "pressure cooker",
    "juicer blender", "room air cooler", "gas geyser",
    "sewing machine",
]
CITIES = ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad",
          "Multan", "Peshawar", "Quetta", "Sialkot", "Hyderabad",
          "Gujranwala", "Bahawalpur"]
OWNERS = ["Support Team A", "Support Team B", "Catalogue Team",
          "Policy Desk", "After-Sales Team", "Content Team"]
SOURCE_TYPES = ["help_article", "product_faq", "support_macro",
                "policy_doc"]

# category -> (title phrase, keyword, english sentence bank)
# Slots: {product} {city} {days} {fee} {pct} {hours}
CATEGORIES = {
    "Delivery": ("delivery timelines and charges", "delivery courier dispatch shipping", [
        "Standard delivery of the {product} to {city} usually takes {days} working days after dispatch from our warehouse.",
        "The delivery charge for the {product} is PKR {fee} within {city}, and it is shown separately at checkout before you confirm.",
        "If the courier cannot reach your address in {city}, they will call twice and then hold the {product} at the local station for {days} days.",
        "Large items such as the {product} are delivered by a two-person team who will place the box in the room you choose.",
        "Delivery slots in {city} run from 9 in the morning to 8 in the evening, and Friday deliveries pause between 12:30 and 2:30.",
        "Cash on delivery is available for the {product} in {city} up to an order value of PKR 150,000.",
        "During Eid and sale weeks, delivery of the {product} to {city} may take {days} extra days because courier volume doubles.",
    ]),
    "Returns & Refunds": ("returns and refund rules", "return refund exchange money back", [
        "You may return the {product} within {days} days of delivery if it is unused and in its original sealed packaging.",
        "Refunds for the {product} are issued to the original payment method within {days} working days after our quality check passes.",
        "A pickup fee of PKR {fee} is deducted when the {product} is collected from your home in {city} for a change-of-mind return.",
        "If the {product} arrives damaged, report it within {hours} hours with photos and we will arrange a free replacement or full refund.",
        "Opened hygiene items and installed parts of the {product} cannot be returned unless they are faulty on arrival.",
        "Exchange of the {product} for a different colour or size in {city} is free once, subject to stock at the nearest warehouse.",
        "Refund status for the {product} can be checked with your order number on the tracking page or through support chat.",
    ]),
    "Payments": ("payment methods and instalments", "payment card bank transfer instalment jazzcash easypaisa", [
        "We accept debit and credit cards, bank transfer, JazzCash and Easypaisa for the {product} at checkout.",
        "Instalment plans for the {product} run for {days} months at {pct}% markup, subject to approval by your bank.",
        "If a card payment for the {product} fails but money is deducted, the bank reverses it automatically within {days} working days.",
        "Cash on delivery for the {product} in {city} carries a small handling fee of PKR {fee} on orders below PKR 5,000.",
        "Bank transfer orders for the {product} are confirmed only after the transferred amount appears in our account, usually within {hours} hours.",
        "Never share your card PIN or one-time code with anyone claiming to confirm your {product} payment.",
        "Partial advance payment of {pct}% may be required for the {product} when delivery is to a remote area near {city}.",
    ]),
    "Warranty": ("warranty cover and claims", "warranty guarantee repair claim service centre", [
        "The {product} carries a {days}-month parts warranty from the date of delivery, covering manufacturing defects only.",
        "To claim warranty for the {product} in {city}, keep the invoice and warranty card and visit the authorised service centre.",
        "Warranty does not cover damage from voltage fluctuation, water entry or unauthorised repair of the {product}.",
        "A warranty inspection fee of PKR {fee} applies if the {product} fault is found to be outside warranty terms.",
        "Motor warranty on the {product} is {pct} years on selected models, as printed on the warranty card in the box.",
        "Warranty claims for the {product} are normally decided within {days} working days after the service centre receives the unit.",
        "Keep the {product} serial number photo saved; it speeds up every warranty claim and replacement decision.",
    ]),
    "Account & Login": ("account login and password help", "account login password sign in otp verification", [
        "If you forget your account password, use the reset link on the login page and a code will be sent to your registered mobile.",
        "Your account is locked for {hours} hours after five wrong password attempts, to protect your {product} order history.",
        "Change the mobile number on your account from profile settings; a verification code is sent to both numbers.",
        "Guest checkout is available for the {product}, but an account lets you track orders and download invoices in {city}.",
        "Never share your login code with support staff; our team will never ask for your password or one-time code.",
        "If your account email is no longer accessible, support can verify identity with your last {product} order details.",
        "Two-step verification adds a code check at login and is recommended for accounts with saved cards in {city}.",
    ]),
    "Product Care": ("care cleaning and maintenance", "care cleaning maintenance filter service tips", [
        "Clean the {product} filter every {days} days in dusty months to keep performance and electricity use under control.",
        "Use a soft dry cloth on the {product} body; never spray water directly on switches, motors or control panels.",
        "A professional service visit for the {product} in {city} costs PKR {fee} and includes inspection and basic cleaning.",
        "Keep the {product} away from direct sunlight and damp walls, which fade panels and damage internal wiring over time.",
        "Replace worn parts of the {product} only with genuine spares; local copies can void the warranty and reduce safety.",
        "Before the summer season, run the {product} for {hours} hours and listen for unusual noise, smell or vibration.",
        "Store the {product} manual and accessories together so seasonal cleaning and service visits stay simple.",
    ]),
    "Orders & Tracking": ("order tracking and changes", "order tracking status cancel change address", [
        "Track your {product} order from the orders page; the status changes to shipped once the courier scans the parcel.",
        "You can change the delivery address for the {product} in {city} until the order is packed, after that the courier must be called.",
        "Cancelling the {product} before dispatch is free; after dispatch a return fee of PKR {fee} may apply.",
        "Order confirmation for the {product} arrives by SMS and email within {hours} minutes of a successful checkout.",
        "If tracking shows delivered but the {product} has not arrived in {city}, report it within {days} days for investigation.",
        "Split shipments happen when the {product} and its accessories leave different warehouses on different days.",
        "Bulk orders of the {product} above {pct} units get a dedicated coordinator and a single consolidated invoice.",
    ]),
    "Promotions": ("sale offers and voucher rules", "promotion sale voucher discount coupon offer", [
        "Sale prices on the {product} apply only during the announced sale window and cannot be combined with other vouchers.",
        "A voucher gives {pct}% off the {product} up to a maximum discount printed on the voucher itself.",
        "Free delivery promotions for the {product} in {city} require a minimum order value shown on the campaign banner.",
        "If a promoted {product} order is returned, the voucher value is not refunded in cash and cannot be reused.",
        "Bank card discounts on the {product} are limited to one transaction per card per day during the campaign.",
        "Price-match requests for the {product} must be raised within {hours} hours of ordering with a valid competitor link.",
        "Clearance stock of the {product} is sold as displayed in {city} and may have minor box damage noted on the page.",
    ]),
}

ROMAN_URDU = {
    "Delivery": [
        "{product} ki delivery {city} mein aam tor par {days} working din mein ho jati hai, dispatch ke baad.",
        "Delivery charges PKR {fee} hain aur checkout par alag se dikhaye jate hain, order confirm karne se pehle.",
        "Agar courier aap ke address par na pohanch sake to woh do dafa call karega aur parcel {days} din station par rakhega.",
        "Cash on delivery {city} mein {product} ke liye available hai, PKR 150,000 tak ke order par.",
        "Eid aur sale ke hafton mein delivery mein {days} din extra lag sakte hain kyun ke courier ka load barh jata hai.",
        "Bari cheezon ki delivery do bandon ki team karti hai jo box aap ke bataye hue kamre mein rakh deti hai.",
    ],
    "Returns & Refunds": [
        "Aap {product} ko delivery ke {days} din ke andar wapas kar sakte hain agar woh istemal na hua ho aur packing band ho.",
        "Refund asal payment method par {days} working din mein bheja jata hai, quality check pass hone ke baad.",
        "Agar {product} toota hua mile to {hours} ghanton ke andar photo bhej kar report karein, replacement muft milega.",
        "Ghar se pickup ki fee PKR {fee} hai jab return sirf pasand badalne ki wajah se ho {city} mein.",
        "Refund ki maloomat order number se tracking page par ya support chat se mil sakti hai.",
        "Rang ya size ki tabdeeli {city} mein aik dafa muft hai, stock available hone par.",
    ],
    "Payments": [
        "{product} ke liye hum debit card, credit card, bank transfer, JazzCash aur Easypaisa qabool karte hain.",
        "Qistoon ka plan {days} mahine ka hai aur {pct}% markup lagta hai, bank ki manzoori ke baad.",
        "Agar card payment fail ho jaye lekin paisay kat jayein to bank {days} working din mein wapas kar deta hai.",
        "Apna card PIN ya one-time code kisi ko na dein, hamari team kabhi ye nahi mangti.",
        "Bank transfer wala order tab confirm hota hai jab raqam hamare account mein nazar aye, aam tor par {hours} ghanton mein.",
        "Door daraz ilaqon ke liye {pct}% advance payment zaroori ho sakti hai {city} ke qareeb.",
    ],
    "Warranty": [
        "{product} par {days} mahine ki parts warranty hai jo sirf manufacturing kharabi ko cover karti hai.",
        "Warranty claim ke liye invoice aur warranty card sambhal kar rakhein aur {city} ke authorised service centre jayein.",
        "Voltage ke utaar charhao ya pani se hone wala nuqsan warranty mein shamil nahi hai.",
        "Agar kharabi warranty se bahar nikli to inspection fee PKR {fee} lag sakti hai.",
        "Warranty claim ka faisla aam tor par {days} working din mein ho jata hai unit milne ke baad.",
        "{product} ke serial number ki photo save rakhein, is se claim jaldi process hota hai.",
    ],
}
# categories without a Roman Urdu bank fall back to English body but
# keep the roman_ur language label only when a bank exists (below).

URDU_SCRIPT = {
    "Delivery": [
        "{product} کی ترسیل {city} میں عام طور پر {days} کاروباری دنوں میں ہو جاتی ہے۔",
        "ترسیل کے چارجز {fee} روپے ہیں اور آرڈر کی تصدیق سے پہلے الگ دکھائے جاتے ہیں۔",
        "اگر کورئیر آپ کے پتے تک نہ پہنچ سکے تو وہ دو مرتبہ کال کرے گا اور پارسل {days} دن اسٹیشن پر رکھے گا۔",
        "نقد ادائیگی پر ترسیل {city} میں دستیاب ہے، ڈیڑھ لاکھ روپے تک کے آرڈر پر۔",
        "عید اور سیل کے ہفتوں میں ترسیل میں {days} دن اضافی لگ سکتے ہیں۔",
        "بڑی اشیا کی ترسیل دو افراد کی ٹیم کرتی ہے جو ڈبہ آپ کے بتائے ہوئے کمرے میں رکھ دیتی ہے۔",
    ],
    "Returns & Refunds": [
        "آپ {product} کو ترسیل کے {days} دن کے اندر واپس کر سکتے ہیں اگر وہ استعمال نہ ہوا ہو۔",
        "رقم کی واپسی اصل ادائیگی کے طریقے پر {days} کاروباری دنوں میں کی جاتی ہے۔",
        "اگر {product} ٹوٹا ہوا ملے تو {hours} گھنٹوں کے اندر تصویر بھیج کر رپورٹ کریں۔",
        "گھر سے واپسی کی فیس {fee} روپے ہے جب واپسی صرف پسند بدلنے کی وجہ سے ہو۔",
        "رقم کی واپسی کی معلومات آرڈر نمبر سے ٹریکنگ صفحے پر مل سکتی ہے۔",
        "رنگ یا سائز کی تبدیلی {city} میں ایک مرتبہ مفت ہے، اسٹاک موجود ہونے پر۔",
    ],
    "Payments": [
        "{product} کے لیے ہم ڈیبٹ کارڈ، کریڈٹ کارڈ، بینک ٹرانسفر، جاز کیش اور ایزی پیسہ قبول کرتے ہیں۔",
        "اقساط کا منصوبہ {days} ماہ کا ہے اور {pct} فیصد مارک اپ لگتا ہے۔",
        "اگر کارڈ ادائیگی ناکام ہو جائے لیکن رقم کٹ جائے تو بینک {days} کاروباری دنوں میں واپس کر دیتا ہے۔",
        "اپنا کارڈ پن یا ون ٹائم کوڈ کسی کو نہ دیں، ہماری ٹیم کبھی یہ نہیں مانگتی۔",
        "بینک ٹرانسفر والا آرڈر تب تصدیق ہوتا ہے جب رقم ہمارے اکاؤنٹ میں نظر آئے۔",
        "دور دراز علاقوں کے لیے {pct} فیصد پیشگی ادائیگی ضروری ہو سکتی ہے۔",
    ],
    "Warranty": [
        "{product} پر {days} ماہ کی پرزوں کی وارنٹی ہے جو صرف تیاری کی خرابی کو شامل کرتی ہے۔",
        "وارنٹی دعوے کے لیے رسید اور وارنٹی کارڈ سنبھال کر رکھیں اور {city} کے سروس سینٹر جائیں۔",
        "وولٹیج کے اتار چڑھاؤ یا پانی سے ہونے والا نقصان وارنٹی میں شامل نہیں ہے۔",
        "اگر خرابی وارنٹی سے باہر نکلی تو معائنے کی فیس {fee} روپے لگ سکتی ہے۔",
        "وارنٹی دعوے کا فیصلہ عام طور پر {days} کاروباری دنوں میں ہو جاتا ہے۔",
        "{product} کے سیریل نمبر کی تصویر محفوظ رکھیں، اس سے دعویٰ جلدی نمٹتا ہے۔",
    ],
}

FIRST = ["Ahmed", "Fatima", "Ali", "Ayesha", "Usman", "Maryam",
         "Bilal", "Hira", "Hassan", "Zainab", "Omar", "Noor"]
LAST = ["Khan", "Malik", "Sheikh", "Butt", "Chaudhry", "Raza",
        "Iqbal", "Aslam", "Qureshi", "Shah"]


def slots(rng, product, city):
    return dict(product=product, city=city,
                days=rng.choice([2, 3, 4, 5, 7, 10, 14, 30]),
                fee=rng.choice([149, 199, 249, 299, 399, 499, 750]),
                pct=rng.choice([5, 8, 10, 12, 15, 20, 25]),
                hours=rng.choice([12, 24, 48, 72]))


def make_body(rng, category, product, city, language):
    if language == "roman_ur" and category in ROMAN_URDU:
        bank = ROMAN_URDU[category]
    elif language == "ur" and category in URDU_SCRIPT:
        bank = URDU_SCRIPT[category]
    else:
        language = "en"
        bank = CATEGORIES[category][2]
    chosen = rng.sample(bank, k=min(len(bank), rng.randint(5, 7)))
    s = slots(rng, product, city)
    sentences = [t.format(**s) for t in chosen]
    # one distinctive detail sentence (unique-ish numbers/place)
    ref = rng.randint(100, 999)
    if language == "roman_ur":
        sentences.append(
            f"Reference note {ref}: {city} desk ke liye {product} "
            f"ka ye page har mahine review hota hai.")
    elif language == "ur":
        sentences.append(
            f"حوالہ نوٹ {ref}: {city} ڈیسک کے لیے یہ صفحہ ہر ماہ "
            f"جانچا جاتا ہے۔")
    else:
        sentences.append(
            f"Reference note {ref}: the {city} desk reviews this "
            f"{product} page every month and updates fees when "
            f"courier or service rates change.")
    rng.shuffle(sentences)
    return " ".join(sentences), language


def plant_pii(rng, body):
    """Append 1-3 invented PII items; return (body, {type: count})."""
    counts = {}
    kinds = rng.sample(["email", "phone", "cnic", "order_id"],
                       k=rng.randint(1, 3))
    notes = []
    for kind in kinds:
        if kind == "email":
            val = (f"{rng.choice(FIRST).lower()}."
                   f"{rng.choice(LAST).lower()}"
                   f"{rng.randint(10, 99)}@example-mail.pk")
            notes.append(f"Customer email on file: {val}.")
        elif kind == "phone":
            val = f"03{rng.randint(0, 49):02d}-{rng.randint(1000000, 9999999)}"
            notes.append(f"Call the customer back on {val} after 6 pm.")
        elif kind == "cnic":
            val = (f"3{rng.randint(1000, 5999)}-"
                   f"{rng.randint(1000000, 9999999)}-{rng.randint(0, 9)}")
            notes.append(f"CNIC copied from the form: {val}.")
        else:
            val = f"ORD-{rng.randint(100000, 999999)}"
            notes.append(f"Linked order {val} for this case.")
        counts[kind] = counts.get(kind, 0) + 1
    return body + " " + " ".join(notes), counts


def add_junk(rng, body):
    kind = rng.choice(["html", "whitespace", "encoding", "entities"])
    if kind == "html":
        parts = body.split(". ")
        return "<div class=\"kb\"><p>" + "</p><p>".join(parts) + \
               "</p></div>"
    if kind == "whitespace":
        return "  " + body.replace(". ", ".   \r\n\t ") + "   "
    if kind == "encoding":
        return (body.replace("'", "â€™").replace("-", "â€“")
                .replace("PKR", "PKRÂ").replace(" ", " Â ", 1))
    return body.replace(" ", "&nbsp; ", 12).replace("&", "&amp;")


def main():
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    docs, defects = [], []
    seq = [0]

    def next_id():
        seq[0] += 1
        return f"DOC-{seq[0]:04d}"

    def add(doc, defect):
        docs.append(doc)
        d = {"doc_id": doc["doc_id"], "planted_exact_dup_of": "",
             "planted_near_dup_of": "", "planted_stale_of": "",
             "planted_stub": 0, "planted_junk": 0,
             "planted_pii_email": 0, "planted_pii_phone": 0,
             "planted_pii_cnic": 0, "planted_pii_order_id": 0}
        d.update(defect)
        defects.append(d)

    base = []
    used_titles = set()
    cats = list(CATEGORIES)
    n_base = 360
    for i in range(n_base):
        category = cats[i % len(cats)]
        product = PRODUCTS[rng.randrange(len(PRODUCTS))]
        city = rng.choice(CITIES)
        lang_roll = rng.random()
        language = ("roman_ur" if lang_roll < 0.15 else
                    "ur" if lang_roll < 0.25 else "en")
        body, language = make_body(rng, category, product, city,
                                   language)
        phrase = CATEGORIES[category][0]
        title = f"{phrase.capitalize()} — {product} ({city})"
        if title in used_titles:  # keep base titles unique
            title = f"{title} guide {i}"
        used_titles.add(title)
        updated = date(2025, 6, 1) + timedelta(
            days=rng.randint(0, 540))
        doc = {
            "doc_id": next_id(), "title": title, "body": body,
            "source_type": rng.choice(SOURCE_TYPES),
            "category": category, "language": language,
            "owner": rng.choice(OWNERS),
            "updated_at": updated.isoformat(),
            "version": rng.randint(2, 4),
            "tags": f"{product}; {CATEGORIES[category][1]}",
        }
        base.append(doc)
        add(doc, {})

    # --- planted exact duplicates (same title/body/version) ---
    for src in rng.sample(base, 40):
        dup = dict(src, doc_id=next_id())
        add(dup, {"planted_exact_dup_of": src["doc_id"]})

    # --- planted near-duplicates (small edits, same version) ---
    for src in rng.sample(base, 35):
        body = src["body"]
        words = body.split()
        # drop one sentence-ish span and swap a few words
        if len(words) > 60:
            cut = rng.randint(20, 40)
            words = words[:cut] + words[cut + rng.randint(6, 12):]
        body = " ".join(words)
        for a, b in [("usually", "normally"), ("within", "inside"),
                     ("please", "kindly"), ("check", "verify")]:
            body = body.replace(a, b, 1)
        dup = dict(src, doc_id=next_id(), body=body)
        add(dup, {"planted_near_dup_of": src["doc_id"]})

    # --- planted stale older versions (same title, lower version,
    #     old date, one number changed) ---
    for src in rng.sample(base, 30):
        body = src["body"]
        for a, b in [("PKR 249", "PKR 149"), ("7 days", "14 days"),
                     ("30 days", "15 days"), ("5%", "2%")]:
            if a in body:
                body = body.replace(a, b, 1)
                break
        else:
            body = body + " Old rate applies until further notice."
        old = date(2024, 1, 1) + timedelta(days=rng.randint(0, 300))
        dup = dict(src, doc_id=next_id(), body=body,
                   version=max(1, src["version"] - 1),
                   updated_at=old.isoformat())
        add(dup, {"planted_stale_of": src["doc_id"]})

    # --- planted empty / stub docs ---
    stub_bodies = ["", "TODO", "Coming soon.", "See attachment.",
                   "Draft - to be written", "N/A", "  ",
                   "Update this page.", "TBD by team", "x"]
    for i in range(25):
        category = rng.choice(cats)
        doc = {
            "doc_id": next_id(),
            "title": f"Untitled draft {i + 1} — {category}",
            "body": stub_bodies[i % len(stub_bodies)],
            "source_type": rng.choice(SOURCE_TYPES),
            "category": category, "language": "en",
            "owner": rng.choice(OWNERS),
            "updated_at": (date(2025, 1, 1) + timedelta(
                days=rng.randint(0, 600))).isoformat(),
            "version": 1, "tags": "",
        }
        add(doc, {"planted_stub": 1})

    # --- PII-only docs (become stubs after redaction) ---
    for i in range(5):
        # values only, no labels: after redaction nothing but
        # placeholders remains, so these must drop as stubs
        email = (f"{rng.choice(FIRST).lower()}."
                 f"{rng.choice(LAST).lower()}"
                 f"{rng.randint(10, 99)}@example-mail.pk")
        phone = (f"03{rng.randint(0, 49):02d}-"
                 f"{rng.randint(1000000, 9999999)}")
        body = f"{email} {phone}"
        counts = {"email": 1, "phone": 1}
        doc = {
            "doc_id": next_id(),
            "title": f"Support note fragment {i + 1}",
            "body": body, "source_type": "support_macro",
            "category": "Account & Login", "language": "en",
            "owner": "Support Team A",
            "updated_at": "2026-03-01", "version": 1, "tags": "",
        }
        add(doc, {"planted_stub": 1,
                  **{f"planted_pii_{k}": v
                     for k, v in counts.items()}})

    # --- junk + PII + missing metadata sprinkled over copies of
    #     the defect ledger for docs already added (base + dups).
    #     Applied to the doc rows themselves; ledger updated. ---
    defect_by_id = {d["doc_id"]: d for d in defects}
    real_docs = [d for d in docs if d["body"].strip()
                  and len(d["body"].split()) > 20]
    # junk first, then PII appended clean (encoding junk would
    # otherwise mangle the planted PII patterns themselves)
    for doc in rng.sample(real_docs, 80):
        doc["body"] = add_junk(rng, doc["body"])
        defect_by_id[doc["doc_id"]]["planted_junk"] = 1
    for doc in rng.sample(real_docs, 70):
        doc["body"], counts = plant_pii(rng, doc["body"])
        for k, v in counts.items():
            defect_by_id[doc["doc_id"]][f"planted_pii_{k}"] += v
    for doc in docs:
        if rng.random() < 0.12:
            doc["category"] = ""
        if rng.random() < 0.15:
            doc["language"] = ""
        if rng.random() < 0.20:
            doc["owner"] = ""

    rng.shuffle(docs)
    defect_by_id = {d["doc_id"]: d for d in defects}
    defects = [defect_by_id[d["doc_id"]] for d in docs]

    fields = ["doc_id", "title", "body", "source_type", "category",
              "language", "owner", "updated_at", "version", "tags"]
    with open(RAW / "documents_SAMPLE.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(docs)
    with open(RAW / "planted_defects_SAMPLE.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(defects[0]))
        w.writeheader()
        w.writerows(defects)
    pii = sum(d[f"planted_pii_{k}"] for d in defects
              for k in ("email", "phone", "cnic", "order_id"))
    print(f"generated {len(docs)} SAMPLE docs "
          f"({n_base} base, planted PII items {pii})")


if __name__ == "__main__":
    main()
