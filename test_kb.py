import pytest

from bhashadesk.kb import KnowledgeBase

KB = KnowledgeBase()


@pytest.mark.parametrize(
    "query,expected",
    [
        ("When will I get my refund money?", "FAQ-2"),
        ("How many days until my parcel arrives?", "FAQ-3"),
        ("Do you have cash on delivery?", "FAQ-5"),
        ("Can I cancel after shipping?", "FAQ-6"),
        ("रिफंड के पैसे कितने दिन में आते हैं?", "FAQ-2"),
        ("डिलीवरी में कितना समय लगता है?", "FAQ-3"),
        ("రిఫండ్ రావడానికి ఎన్ని రోజులు పడుతుంది?", "FAQ-2"),
        ("డెలివరీ ఎన్ని రోజుల్లో అవుతుంది?", "FAQ-3"),
    ],
)
def test_top_hit(query, expected):
    assert KB.search(query)[0]["id"] == expected


def test_nonsense_returns_nothing():
    assert KB.search("zzzzqqqq xxxxyyyy") == []
