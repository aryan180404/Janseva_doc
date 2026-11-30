def _collect_until_address(api):
    api.create("income_certificate")
    for answer in ["Asha Patil", "Ramesh Patil", "15 August 1998", "9876543210"]:
        api.say(answer)
    return api.say("12 Lake Road, Shivaji Nagar, Pune")


def test_spoken_address_is_read_out_once_and_the_call_moves_on(api):
    turn = _collect_until_address(api)
    assert "I've got 12 Lake Road, Shivaji Nagar, Pune" in turn["reply"]
    assert "district" in turn["reply"].lower()

    turn = api.say("add Flat 38")
    assert turn["application"]["fields"]["address"]["value"].endswith("Pune, Flat 38")
    assert "I've got" not in turn["reply"] and "district" in turn["reply"].lower()


def test_no_keeps_the_address(api):
    _collect_until_address(api)

    turn = api.say("no, remove Shivaji Nagar")

    assert turn["application"]["fields"]["address"]["value"] == "12 Lake Road, Pune"
    assert "I've got" not in turn["reply"]


def test_where_i_live_answers_district_without_replacing_the_address(api):
    _collect_until_address(api)

    turn = api.say("I live in Shivaji Nagar, Pune")

    fields = turn["application"]["fields"]
    assert fields["district"]["value"] == "Pune"
    assert fields["address"]["value"] == "12 Lake Road, Shivaji Nagar, Pune"
    assert "district" not in turn["reply"].lower()


def _ration_until_count(api):
    api.create("ration_card", "en")
    for answer in ["Aryan Sharma", "15 August 1998", "12 Lake Road, Nagpur", "440001", "9876543210", "2.4 lakh"]:
        api.say(answer)


def test_family_of_four_asks_for_three_names_one_by_one(api):
    _ration_until_count(api)
    turn = api.say("four")
    assert "first one" in turn["reply"]
    assert "number 2" in api.say("Sita Sharma")["reply"]
    assert "last one, number 3" in api.say("Ram Sharma")["reply"]
    turn = api.say("Meena Sharma")
    assert turn["application"]["fields"]["family_member_names"]["value"] == "Sita Sharma, Ram Sharma, Meena Sharma"
    assert turn["application"]["stage"] == "documents"


def test_several_names_in_one_answer_count(api):
    _ration_until_count(api)
    api.say("four")
    assert "last one, number 3" in api.say("Sita and Ram")["reply"]


def test_family_of_one_is_not_asked_for_names(api):
    _ration_until_count(api)
    assert api.say("one")["application"]["stage"] == "documents"