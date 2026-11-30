import pytest

from app import corrections


def _ration(api, *answers):
    api.create("ration_card", "en")
    for answer in ["Usha Sharma", "15 August 1998", "12 Lake Road, Nagpur", "440001", "9876543210", "2.4 lakh", *answers]:
        turn = api.say(answer)
    return turn


def _value(turn, field):
    return turn["application"]["fields"][field]["value"]


def test_name_is_corrected_later_and_the_question_stays(api):
    api.create("ration_card", "en")
    api.say("Usha Sharma")
    turn = api.say("my name is Asha Sharma, not Usha Sharma")
    assert _value(turn, "full_name") == "Asha Sharma"
    assert "I've changed that to Asha Sharma." in turn["reply"] and "born" in turn["reply"]


def test_own_name_is_corrected_while_member_names_are_asked(api):
    _ration(api, "four")
    turn = api.say("my name is Asha Sharma not Usha Sharma")
    assert _value(turn, "full_name") == "Asha Sharma" and _value(turn, "family_member_names") is None
    assert "first one" in turn["reply"]


def test_more_members_asks_for_more_names(api):
    _ration(api, "three", "Ram", "Sita")
    turn = api.say("I have 5 family members instead of 3")
    assert _value(turn, "family_members_count") == "5" and _value(turn, "family_member_names") == "Ram, Sita"
    assert "next, number 3" in turn["reply"]


def test_fewer_members_asks_for_the_names_again(api):
    _ration(api, "four", "Ram", "Sita", "Meena")
    turn = api.say("I have 2 family members not 4")
    assert _value(turn, "family_members_count") == "2" and _value(turn, "family_member_names") is None
    assert "other person" in turn["reply"]


def test_one_member_name_is_replaced(api):
    _ration(api, "four", "Ram", "Sham")
    turn = api.say("it's Shyam not Sham")
    assert _value(turn, "family_member_names") == "Ram, Shyam" and "last one, number 3" in turn["reply"]


def test_change_without_a_value_asks_that_question_again(api):
    api.create("ration_card", "en")
    api.say("Usha Sharma")
    api.say("15 August 1998")
    turn = api.say("I want to change my date of birth")
    assert "born" in turn["reply"] and turn["application"]["pending_field_id"] == "date_of_birth"
    turn = api.say("16 August 1999")
    assert _value(turn, "date_of_birth") == "1999-08-16" and "address" in turn["reply"]


def test_go_back_redoes_the_last_answer(api):
    api.create("ration_card", "en")
    api.say("Usha Sharma")
    turn = api.say("go back")
    assert turn["application"]["pending_field_id"] == "full_name"
    turn = api.say("Asha Sharma")
    assert _value(turn, "full_name") == "Asha Sharma" and "born" in turn["reply"]


@pytest.mark.parametrize("field,said,kept", [
    ("full_name", "Asha, not Usha", "Asha"),
    ("district", "Pune instead of Nashik", "Pune"),
    ("address", "Flat 2, not far from Sancheti Hospital", "Flat 2, not far from Sancheti Hospital"),
])
def test_only_the_new_part_is_kept(field, said, kept):
    assert corrections.kept_part(field, said) == kept