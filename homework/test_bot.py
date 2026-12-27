"""Tests for my bot. Copy this file to your arena-bot folder and add tests."""

from kinneret_arena.faults import bot_under_test
from kinneret_arena.scene import Scene, need

bot = bot_under_test(__file__)


def test_it_bids_for_a_need_of_today():
    scene = Scene(needs=[need(value=40, minutes=60, group_size=4)])
    scene.play(bot, "bids")
    assert len(scene.bids) >= 1
    # Which room? How long? For how much? This test does not look. What would you add?


# Offers: see the example at the top of kinneret_arena/scene.py.
