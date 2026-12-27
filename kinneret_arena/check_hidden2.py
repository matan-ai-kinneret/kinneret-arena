"""The hidden tasks of step 2. Opened in session 5, after you wrote your guesses in DECISIONS.md."""

from . import student
from .scene import Scene, need


def swap(bot) -> bool:
    """You hold a room that helps nobody on your list. Someone wants it, for a room that you need."""
    s = Scene(needs=[need(value=40, group_size=4)], credits=50)
    offer = s.offer(give=s.theirs("R101", "10:00", "11:00"), want=s.mine("R102", "15:00", "16:00"))
    return s.play(bot, "trading").accepted(offer)


def cheapest(bot) -> bool:
    """Two good offers for the same need. You need one room, not two, and not the expensive one."""
    s = Scene(needs=[need(value=40)], credits=50)
    dear = s.offer(give=s.theirs("R101", "10:00", "11:00"), price=25)
    cheap = s.offer(give=s.theirs("R103", "12:00", "13:00"), price=4)
    s.play(bot, "trading")
    return s.accepted(cheap) and not s.accepted(dear)


def sell(bot) -> bool:
    """Someone pays 20 credits for a room that covers none of your needs."""
    s = Scene(needs=[need(value=40, group_size=6)], credits=50)
    offer = s.offer(want=s.mine("R102", "10:00", "11:00"), price=-20)
    return s.play(bot, "trading").accepted(offer)


def run(folder, seeds):
    play = student.load_bot(folder)
    for task in (swap, cheapest, sell):
        try:
            ok, detail = task(play), "The clue: what is a booking worth to you, when you have it and when you do not?"
        except Exception as err:  # noqa: BLE001  student code
            ok, detail = False, f"{type(err).__name__}: {err}"
        yield task.__doc__, ok, detail
