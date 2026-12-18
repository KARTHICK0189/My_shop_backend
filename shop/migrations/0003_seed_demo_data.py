"""migrate run pannumbodhe demo data (kadai, items, interest slabs, 50 customers) auto-ah add aagum.
Venaam na .env-la SEED_DEMO=False podunga (migrate-ku munnaadi)."""
import os
import random

from django.contrib.auth.hashers import make_password
from django.db import migrations

NAMES = ["முருகன்", "கார்த்திகேயன்", "சரவணன்", "ரமேஷ்", "சுரேஷ்", "செல்வி", "லக்ஷ்மி", "பழனிச்சாமி", "மணிகண்டன்", "விஜயா",
         "ஆனந்த்", "கலைவாணி", "பாலமுருகன்", "தனலட்சுமி", "ராஜேஷ்", "சிவகுமார்", "மீனாட்சி", "குமார்", "அருண்", "பிரியா",
         "ஜெயக்குமார்", "சுந்தரி", "வேல்முருகன்", "கோமதி", "நாகராஜன்", "சுமதி", "ஹரிஹரன்", "காயத்ரி", "தினேஷ்", "பூங்கொடி"]
FATHERS = ["ராமசாமி", "முத்து", "கருப்பையா", "சுப்பிரமணி", "அழகர்", "பெருமாள்", "சின்னசாமி", "கணேசன்", "வீரப்பன்", "மாரிமுத்து"]
STREETS = ["காந்தி ரோடு", "நேரு தெரு", "பஜார் தெரு", "கோவில் தெரு", "பாரதி நகர்", "அண்ணா நகர்", "மெயின் ரோடு", "மேலரத வீதி"]
TOWNS = ["திண்டுக்கல்", "பழனி", "ஒட்டன்சத்திரம்", "நத்தம்", "வத்தலக்குண்டு", "கொடைக்கானல்"]
PROOFS = ["Aadhaar", "Voter ID", "Driving Licence", "Ration Card"]


def seed(apps, schema_editor):
    if os.getenv("SEED_DEMO", "True") != "True":
        return
    User = apps.get_model("auth", "User")
    Customer = apps.get_model("shop", "Customer")
    Shop = apps.get_model("shop", "Shop")
    ItemMaster = apps.get_model("shop", "ItemMaster")
    InterestSlab = apps.get_model("shop", "InterestSlab")
    if Customer.objects.exists():
        return
    random.seed(7)
    if not Shop.objects.exists():
        Shop.objects.create(name="ஸ்ரீ சரவணா பேங்கர்ஸ்", owner_name="Owner", phone="0422-4369568",
                            address="திண்டுக்கல்", default_interest_rate=2, default_duration_months=12)
    for n, t in [("ஸ்டெட்", "Gold"), ("செயின்", "Gold"), ("மோதிரம்", "Gold"), ("நெக்லஸ்", "Gold"), ("ஆரம்", "Gold"),
                 ("அர்ணா", "Gold"), ("கொலுசு", "Silver"), ("வளையல்", "Gold"), ("தோடு", "Gold")]:
        ItemMaster.objects.get_or_create(name=n, defaults={"item_type": t})
    if not InterestSlab.objects.exists():
        InterestSlab.objects.create(name="சிறிய தொகை", min_amount=0, max_amount=9999, rate=3)
        InterestSlab.objects.create(name="சாதாரண வட்டி", min_amount=10000, max_amount=49999, rate=2.5)
        InterestSlab.objects.create(name="பெரிய தொகை", min_amount=50000, rate=2)
    pw = make_password("cust@123")  # ellaa demo customers-kum password: cust@123
    for i in range(1, 51):
        cid = f"{i:07d}"
        name = f"{random.choice(NAMES)} {random.choice('ABCDEKMPRSV')}"
        user = User.objects.create(username=cid, password=pw, first_name=name[:150], is_active=True)
        Customer.objects.create(
            user=user, customer_id=cid, title=random.choice(["திரு", "திருமதி", "செல்வி"]), name=name,
            father_name=random.choice(FATHERS), door_no=str(random.randint(1, 120)),
            street1=random.choice(STREETS), town=random.choice(TOWNS), city="திண்டுக்கல்", pincode="624001",
            mobile=f"50000{i:05d}",  # fake number - nijama SMS pogaadhu
            doc_proof=random.choice(PROOFS), doc_number=str(random.randint(10 ** 11, 10 ** 12 - 1)))


class Migration(migrations.Migration):
    dependencies = [("shop", "0002_interestslab_itemmaster_and_more"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
