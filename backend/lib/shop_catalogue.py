"""Starter shop range (pure data, shared by the FastAPI app and the Django seed command)."""

HOODIE_SIZES = {"XS": 3, "S": 6, "M": 8, "L": 8, "XL": 5, "XXL": 3}
# id, name, description, price pence, stock, sizes, members_only
MERCH_V2 = [
    ("whc-mug", "Wild Hound Enamel Mug", "PLACEHOLDER — forest green enamel camp mug with the Wild Hound mark. Built for flask tea on the summit.", 1400, 30, {}, False),
    ("whc-beanie", "Wild Hound Beanie", "PLACEHOLDER — chunky knit beanie with a woven Wild Hound patch. One size.", 1800, 25, {}, False),
    ("whc-hoodie", "Wild Hound Hoodie", "PLACEHOLDER — heavyweight hoodie with the Wild Hound mark on the chest. Choose your size.", 4500, sum(HOODIE_SIZES.values()), HOODIE_SIZES, False),
    ("whc-suncap", "Wild Hound Sun Cap", "PLACEHOLDER — lightweight cotton cap with a curved peak and an embroidered Wild Hound logo. Adjustable, one size.", 2000, 25, {}, False),
    ("whc-bottle", "Wild Hound Water Bottle", "PLACEHOLDER — insulated stainless steel bottle, keeps water cold on long summer hill days. 750 ml.", 1800, 30, {}, False),
    ("whc-sticker", "Wild Hound Sticker", "PLACEHOLDER — weatherproof vinyl sticker for bottles, flasks and car windows.", 300, 200, {}, False),
    ("whc-journal", "Dog Training Journal", "PLACEHOLDER — lay-flat hardback journal with ruled pages to log sessions, wins and walks.", 1500, 30, {}, False),
    ("whc-skills-book", "Wild Hound Skills Book", "PLACEHOLDER — printed guide to all 14 Wild Hound skills and their levels. Members only, posted to you.", 2000, 40, {}, True),
]


PATCH_PENCE, PATCH_STOCK = 600, 50
