"""My arena bot. Three decisions are open: TODO 1, 2 and 3.

The code around them runs, but it has bugs, like any first draft. Nothing here tells you where they are.
"""


def play(game, phase):
    """The arena calls this twice a day: first with phase "bids", then with phase "trading"."""
    if phase == "bids":
        bid_for_today(game)


def bid_for_today(game):
    market = game.see_market()
    status = game.my_status()
    today = market["round"] - 1                       # needs count the days from 0 (Sunday)
    for need in status["needs"]:
        if need["day"] != today:
            continue
        room = choose_room(need, market["rooms"])
        if room is None:
            continue
        start = choose_start(need, room)
        credits = choose_credits(need, status)
        if start is None or credits < 1:
            continue
        game.place_bid(room["room_id"], start, add_minutes(start, need["minutes"]), credits)


def choose_room(need, rooms):
    """Return one of `rooms`, or None to skip this need.

    need: {"minutes": 90, "group_size": 5, "screen": True, "value": 30, ...}
    room: {"room_id": "R103", "capacity": 6, "has_screen": True, "free_30min_starts": ["08:00", "08:30", ...]}
    """
    # TODO 1. Must: the room covers the need (rules/core-rules.md, "Score").
    # You decide: which room, when several fit?  (fits() below may help)
    return None


def choose_start(need, room):
    """Return a start time such as "10:00", or None."""
    # TODO 2. Must: the room is free from the start to the end of the booking.
    # You decide: which hour? Where will the other players be?  (is_free() below may help)
    return None


def choose_credits(need, status):
    """Return how many credits to bid: a whole number. 0 means no bid."""
    # TODO 3. Must: never more than you can pay.
    # You decide: what is this need worth to you? A credit you keep is worth points too.
    return 0


def fits(need, room):
    """Is the room good enough for this need?"""
    return room["capacity"] > need["group_size"] and (room["has_screen"] or not need["screen"])


def is_free(room, start, minutes):
    """Is the room free from `start`, for `minutes`?"""
    for passed in range(0, minutes - 30, 30):
        if add_minutes(start, passed) not in room["free_30min_starts"]:
            return False
    return True


def add_minutes(start, minutes):
    """add_minutes("10:30", 90) is "12:00"."""
    hour, minute = map(int, start.split(":"))
    total = hour * 60 + minute + minutes
    return f"{total // 60:02d}:{total % 60:02d}"
