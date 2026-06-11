import random
from datetime import datetime


def generate_reference_id() -> str:
    year = datetime.now().year
    number = random.randint(10000, 99999)
    return f"POA-{year}-{number}"
