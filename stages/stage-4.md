# Stage 4: a live match, everybody against everybody

New: `kinneret_arena/host.py` (the lecturer's computer runs the match), `kinneret_arena/play.py` (you join from
yours), and `kinneret_arena/server.py` (the seven tools, as an MCP server).

In class, the address and the join code are on the projector. Your bot runs here, on your computer, and talks to the
arena over the network. Nothing that you wrote runs on the lecturer's computer.

```bash
source .venv/Scripts/activate
cd ~/kinneret/roombook-py
python -m kinneret_arena.play --server <the address> --code <the code> --name <your name> --bot arena-bot/bot.py
```

You should see: `Joined as ...`, then one line for every phase, then `Match over`. The table is on the projector.

1. Open `kinneret_arena/server.py`. Every tool is a function with a description. Why does `place_bid` have no
   parameter that says who you are?
2. Find one move in the match that lost you points. Was it your bot, or was it the network (an action too late)?

Practise at home: run your own match, and join it from a second terminal.

```bash
python -m kinneret_arena.host --phase-seconds 10 --start-after 20
python -m kinneret_arena.play --server http://localhost:8800 --code <the code it prints> --name me --bot ~/kinneret/roombook-py/arena-bot/bot.py
```
