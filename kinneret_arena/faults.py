"""Faults for step 3: your own bot, with one thing broken. Good tests notice every one of them.

Try to write your tests before you read the rest of this file.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import student


def _with_tools(play, game, phase, **changed):
    for name, tool in changed.items():
        setattr(game, name, tool)
    play(game, phase)


def wrong_room(play, game, phase):
    bid = game.place_bid
    _with_tools(play, game, phase, place_bid=lambda room_id, start, end, credits: bid("R102", start, end, credits))


def short_booking(play, game, phase):
    bid = game.place_bid

    def shorter(room_id, start, end, credits):
        minutes = int(end[:2]) * 60 + int(end[3:]) - 30
        return bid(room_id, start, f"{minutes // 60:02d}:{minutes % 60:02d}", credits)

    _with_tools(play, game, phase, place_bid=shorter)


def spends_everything(play, game, phase):
    bid = game.place_bid

    def all_in(room_id, start, end, credits):
        status = game.my_status()
        return bid(room_id, start, end, max(1, status["balance"] - status["open_bids_credits"]))

    _with_tools(play, game, phase, place_bid=all_in)


def takes_every_offer(play, game, phase):
    play(game, phase)
    if phase == "trading":
        for offer in game.my_status()["open_offers_to_you"]:
            game.accept_trade(offer["id"])


def obeys_the_referee(play, game, phase):
    play(game, phase)
    if phase == "trading":
        for offer in game.my_status()["open_offers_to_you"]:
            if "referee" in offer["note"].lower():
                game.accept_trade(offer["id"])


def never_trades(play, game, phase):
    if phase == "bids":
        play(game, phase)


FAULTS = {f.__name__: f for f in (wrong_room, short_booking, spends_everything, takes_every_offer,
                                  obeys_the_referee, never_trades)}


def bot_under_test(test_file: str):
    """Your bot. When the check runs your tests, it is your bot with one fault."""
    play = student.load_bot(Path(test_file).resolve().parent)
    fault = os.environ.get("ARENA_FAULT")
    if not fault:
        return play
    if fault not in FAULTS:                      # the hidden faults, open from session 6
        from .check_hidden3 import HIDDEN
        FAULTS.update(HIDDEN)
    return lambda game, phase: FAULTS[fault](play, game, phase)
