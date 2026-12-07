"""多益風格的句型產生器：人名、頭銜、公司、城市、日期、金額，補足大寫字母與專有名詞。

真實照片的測試發現 CRNN 最常認錯的是大寫（`Mr.`→`kr.`、`Bonnet`→`Fonnet`），
而 Python 說明文件裡人名和句首大寫很少，所以另外產生這類句子。
"""

from __future__ import annotations

import random

FIRST_NAMES = (
    "Frederic", "Maria", "Kenji", "Aisha", "Daniel", "Sophie", "Carlos", "Hannah", "Wei",
    "Olivia", "Ahmed", "Grace", "Lucas", "Priya", "Thomas", "Yuki", "Elena", "Marcus",
    "Isabel", "Victor", "Chloe", "Rajesh", "Nora", "Pierre", "Hiroshi", "Laura",
)  # fmt: skip
LAST_NAMES = (
    "Bonnet", "Lopez", "Tanaka", "Khan", "Fischer", "Martin", "Okafor", "Nguyen", "Chen",
    "Brooks", "Rossi", "Kowalski", "Murphy", "Silva", "Dubois", "Patel", "Becker", "Larsen",
    "Moreau", "Hughes", "Yamamoto", "Garcia", "Wright", "Novak", "Quinn", "Zhang",
)  # fmt: skip
TITLES = ("Mr.", "Ms.", "Dr.", "Mrs.", "Prof.")
COMPANIES = (
    "Brightway Logistics", "Orion Financial Group", "Summit Hotels", "Greenleaf Foods",
    "Atlas Engineering", "Harbor View Realty", "Nova Electronics", "Westfield Bank",
    "Pinecrest Medical Center", "Bluewater Airlines", "Keystone Publishing", "Vertex Software",
)  # fmt: skip
CITIES = (
    "Paris", "Tokyo", "Chicago", "Toronto", "Berlin", "Sydney", "Singapore", "London",
    "Madrid", "Seoul", "Boston", "Brussels", "Vancouver", "Dublin", "Taipei", "Lisbon",
)  # fmt: skip
DEPARTMENTS = (
    "Human Resources", "Accounting", "Marketing", "Customer Service", "Research and Development",
    "Sales", "Shipping", "Maintenance", "Public Relations", "Legal",
)  # fmt: skip
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
EVENTS = (
    "annual conference", "board meeting", "product launch", "training session",
    "awards ceremony", "job fair", "charity dinner", "trade show", "press conference",
)  # fmt: skip
ITEMS = (
    "laptops", "office chairs", "printer cartridges", "brochures", "uniforms",
    "conference tickets", "shipping boxes", "safety helmets", "business cards",
)  # fmt: skip

_TEMPLATES = (
    "{title} {last} will lead the {event} on {day}, {month} {date}.",
    "Please welcome {title} {first} {last}, our new director of {dept}.",
    "{company} has opened a new office in {city}.",
    "The {event} has been moved to {day} at {time}.",
    "All employees must submit their reports to {title} {last} by {day}.",
    "{first} {last} from {company} called about the order of {qty} {item}.",
    "Tickets for the {event} cost ${price} per person.",
    "The {dept} Department is located on the {floor} floor.",
    "{company} reported record sales in {month}.",
    "Our flight to {city} departs at {time} from Gate {gate}.",
    "Questions {q1}-{q2} refer to the following {doc}.",
    "Thank you for choosing {company}. Your order number is {order}.",
    "{title} {last} has worked at {company} for {years} years.",
    "The {event} in {city} attracted more than {qty} visitors.",
    "Contact {first} in {dept} at extension {ext} for details.",
    "On {month} {date}, {company} will announce its new CEO.",
    "Dear {title} {last}, thank you for your application.",
    "Room {room} is reserved for the {event} until {time}.",
    "{first} {last}, Manager, {dept}, {company}",
    "Welcome to {city}! Enjoy your stay at {company}.",
)
_DOCS = ("talk", "e-mail", "advertisement", "article", "notice", "memo", "conversation")
_FLOORS = ("first", "second", "third", "fourth", "fifth", "tenth")


def template_sentence(rng: random.Random) -> str:
    template = rng.choice(_TEMPLATES)
    q1 = rng.randint(1, 98)
    hour = rng.randint(1, 12)
    return template.format(
        title=rng.choice(TITLES),
        first=rng.choice(FIRST_NAMES),
        last=rng.choice(LAST_NAMES),
        company=rng.choice(COMPANIES),
        city=rng.choice(CITIES),
        dept=rng.choice(DEPARTMENTS),
        day=rng.choice(DAYS),
        month=rng.choice(MONTHS),
        date=rng.randint(1, 28),
        event=rng.choice(EVENTS),
        item=rng.choice(ITEMS),
        qty=rng.choice((rng.randint(2, 99), rng.randint(100, 9999))),
        price=f"{rng.randint(5, 499)}.{rng.choice(('00', '50', '95', '99'))}",
        time=f"{hour}:{rng.choice(('00', '15', '30', '45'))} {rng.choice(('a.m.', 'p.m.'))}",
        gate=f"{rng.choice('ABCDE')}{rng.randint(1, 40)}",
        floor=rng.choice(_FLOORS),
        q1=q1,
        q2=q1 + 2,
        doc=rng.choice(_DOCS),
        order=f"{rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ')}{rng.randint(10000, 99999)}",
        years=rng.randint(2, 35),
        ext=rng.randint(100, 999),
        room=rng.randint(100, 999),
    )
