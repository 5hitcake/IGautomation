import ig_comment_replies as cr

CAPTION = ("Rate mal: Was kostete Döner (1 Stück) im Jahr 2001? 🤔\n\nA) 3,62 €   B) 5,14 €   C) 2,43 €\n\n"
           "...\n⬇️ Auflösung ⬇️\n\n2001: 3,62 €\n2010: 4,21 €")


def test_quiz_solution_from_caption():
    assert cr.quiz_solution(CAPTION) == "A"
    assert cr.quiz_solution("Döner: Was hat das früher gekostet?\n2001: 3,62 €") is None


def test_quiz_guess_ignores_german_article():
    assert cr.quiz_guess("B") == "B"
    assert cr.quiz_guess("ich sag c 😅") == "C"
    assert cr.quiz_guess("Das war a bissl teuer, oder c?") is None  # zwei Buchstaben
    assert cr.quiz_guess("Wahnsinn wie teuer alles geworden ist, früher war das anders") is None


def test_kaufkraft_replies_right_and_wrong():
    media = {"caption": CAPTION}
    act, msg = cr.reply_kaufkraft({"id": "1", "text": "A!"}, media)
    assert act == "reply" and msg in cr.KAUFKRAFT_RIGHT
    act, msg = cr.reply_kaufkraft({"id": "2", "text": "C"}, media)
    assert "ichtig war A" in msg


def test_poc_crisis_is_never_answered_automatically():
    assert cr.reply_poc({"id": "1", "text": "Ich will nicht mehr leben"}, {})[0] == "ALERT"
    act, msg = cr.reply_poc({"id": "2", "text": "Bitte betet für meine kranke Mutter"}, {})
    assert act == "reply" and msg in cr.PRAYER_REPLIES
    act, msg = cr.reply_poc({"id": "3", "text": "Amen 🙏"}, {})
    assert msg in cr.BLESSINGS


def test_spam_detection():
    assert cr.SPAM.search("Check my page https://x.y") and cr.SPAM.search("DM for promo")
    assert not cr.SPAM.search("Amen, Gott ist gut")


PEOPLE_CAP = ("Look closely.\n\nHow old is he? Guess in the comments before the end 👀\n\n"
              'Person No. 0099 · "Haja"\n\n...\n.\n.\n⬇️ Age ⬇️\n55\n\n#aiportrait')


def test_people_answer_new_and_old_caption():
    assert cr.people_answer(PEOPLE_CAP) == ("Haja", 55)
    assert cr.people_answer('Hook\n\nPerson No. 0005 · "Ana", 30\n\n#x') == ("Ana", 30)


def test_people_age_guess_replies():
    media = {"caption": PEOPLE_CAP}
    assert "55" in cr.reply_people({"id": "1", "text": "55"}, media)[1]
    close = cr.reply_people({"id": "2", "text": "I'd say 53 👀"}, media)[1]
    assert close in [m.format(name="Haja", age=55) for m in cr.PEOPLE_CLOSE]
    off = cr.reply_people({"id": "3", "text": "30"}, media)[1]
    assert off in [m.format(name="Haja", age=55) for m in cr.PEOPLE_OFF]
    assert cr.reply_people({"id": "4", "text": "@friend this is you"}, media)[1] in cr.PEOPLE_TAG
    assert cr.age_guess("Between 30 and 40") is None
