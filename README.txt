FIELDHAND  /  FFXIV GATHERING PROTOTYPE
Miner and Botanist  |  Windows 10 or 11  |  Private-server client

Press F9 to stop. Esc and switching away from the game also stop a live run.
Stay at the computer. A timed path can drift, and nearby targeting can select
another object. Check that your character has inventory space.

START HERE

1. Extract the entire ZIP. Double-click Start.cmd in the Fieldhand folder.
   Keep the command window open. Use the app's close button to exit.

   Fieldhand needs Python 3.10 or newer with Tk. If the launcher cannot find
   it, install the standard Windows version with Tcl/Tk and the launcher.
   https://www.python.org/downloads/windows/

   There are no pip packages. Run as a normal desktop user. Alternatively,
   open a terminal in the extracted Fieldhand folder and run
       py -3 main.py

2. Select your job and material. Use + New for a custom item. Click Practice
   for a simulated run. It sends no game input. It uses a quicker clock and
   simulates three clicks per node, or one with Quick Gathering selected.

3. In your private client, equip the same gathering job. Use borderless or
   windowed mode, close chat, and open a regular gathering node yourself.
   Give the panel time to settle. Keep this first test on One node.

4. With the game focused, point at the center of the stable title text at
   the top of the gathering panel. Press Ctrl + F6 and release both keys.

5. Point at a distinctive part of your desired material's NAME directly
   below the title. Press Ctrl + F7. Let go and keep the mouse still for
   one second. The pointer moves to the title to clear the row highlight.
   Inspect both previews in Fieldhand. Selecting a preset only names the
   profile. The sample you capture determines which row gets clicked.

6. With the same panel visible, keep the cursor off the item and press
   Ctrl + F5. Look for "Match" in the session log. This sends no clicks.
   Repeat steps 4 and 5 when changing resolution, HUD layout or row order.
   If a different row has a similar name, sample the part that differs.

7. If you enabled Quick Gathering in the client, check the corresponding
   box in Fieldhand. This setting tells the bot to click once per node and
   wait. It does not toggle the game's checkbox. Leave "Target and open the
   first node" off when the gathering panel is already open.

8. Return to the game. Press Ctrl + F8, then release both keys promptly.
   Alternatively, click Start in 5s and return to the game within five
   seconds. Keep the mouse still. Press F9 to stop at any time.

HOW IT GATHERS

The bot checks two 112 by 20 pixel text samples at their saved positions.
It waits for repeated matches, checks the hovered row again and clicks.
Without Quick Gathering, it repeats at the configured interval while the
labels match. It stops on a persistent mismatch or a stuck panel. A node
is counted when the panel disappears after a click. Closing it yourself
or losing the panel can look like completion. It never verifies items
received. Check your inventory for yield.

Run modes

  One node          Starts from an open panel by default. To open a nearby
                    node, enable "Target and open the first node" and start
                    beside an unobstructed node with chat closed.

  I move between    You walk to each node and open the panel yourself.
  nodes             The bot waits up to two minutes for the next matching
                    panel. It never issues movement keys in this mode.

  Follow a route    The bot walks the saved segments and tries to open
                    each subsequent node. Set Bindings to match the game.
                    The defaults are F12 for the nearest NPC or object and
                    Num 0 for Confirm. Turn Num Lock on. First test those
                    keys by hand. A different object can be targeted and
                    interacted with before the bot checks the panel.
                    Start in a clear area, away from NPCs and hazards.

TEACH A ROUTE

Use an area with several nodes that show the same material in the same row.
Start with two nearby nodes. Stay on foot. Use the same camera angle, speed,
movement settings and starting position every time.

  1. Close the gathering panel. Stand beside node A, facing your intended
     direction. Press Ctrl + F10 to start teaching.
  2. Walk to node B using W, A, S, D, Q or E. Avoid turning with the mouse,
     jumping, sprinting or mounting. Release the movement keys.
  3. Press Ctrl + F11 at the stop. For more legs, walk and mark each stop.
     Ctrl + F10 finishes and saves. F9 cancels the new recording.
  4. Review Edit route. Return to A at the original heading. Open its panel,
     choose Follow a route and a node limit of 2, then start with Ctrl + F8.
     Watch the first trip. Adjust the timing if the character stops short.

Each nonempty line in Edit route travels from one stop to the next. Separate
steps on a line with a comma. The duration is in seconds. For example,

    W 1.50, E 0.75
    S 1.50, Q 0.75

This example moves twice after the initial node. Replace it with your own
times. WE 0.50 holds two keys together. A dash such as - 0.40 inserts
a pause. Teaching ignores idle time between keys. Enter pauses by hand.
Steps last 0.05 to 20 seconds. Each leg can last up to 45 seconds.

The first node counts toward the limit. Two lines normally mean three
nodes. The bot cycles back to the first line if you raise the limit.
Only repeat a route that ends where it began with the original heading.
The route follows elapsed time. There is no map reading, obstacle avoidance,
automatic recovery, node respawn tracking, job switching or zone travel.

SHORTCUTS IN THE FOCUSED GAME

  Ctrl + F5       Check the saved panel and row without clicking
  Ctrl + F6       Mark the panel heading
  Ctrl + F7       Mark the item, move the pointer away and capture both
  Ctrl + F8       Start with the active profile
  Ctrl + F10      Start or finish teaching a path
  Ctrl + F11      Mark the next stop while teaching
  F9 or Esc       Stop the run or cancel teaching

Shortcuts also reach the game. Clear conflicting bindings. The live adapter
recognizes the FFXIVGAME window class or an exact window title of
FINAL FANTASY XIV or FFXIV. A renamed private client with a different
window class may require adjusting game_in_front() in windows_input.py.

TROUBLESHOOTING

  No match          Use bright stable text, no icons, animated effects,
                    percentages or remaining-attempt counters. Clear
                    overlays, try borderless mode and capture both again.

  No clicks         Check Ctrl + F5 and the session log. A check requires
                    87% correlation on both samples. A changed, obscured or
                    inaccessible panel can stop a run. Some clients ignore
                    synthetic mouse or keyboard input.

  Stops after one   Verify Quick Gathering matches the game's own setting.
  click             Leave it off in both places for repeated clicks.

  Stops en route    Check the two target bindings by hand and move the end
                    of the leg closer to the new node. If movement drifts,
                    switch to "I move between nodes" and navigate yourself.

  Stops unexpectedly   F9, Esc, a focus change, window movement or a resize
                       can interrupt the run. A run ends at 60 nodes or
                       30 minutes at the latest. A stuck panel gets at most
                       10 clicks or 65 seconds. Restart from the first node.

LOCAL DATA AND TESTS

Settings are in %LOCALAPPDATA%\Fieldhand\settings.json on Windows. They
include profile names, bindings, two small grayscale label samples and the
saved movement durations for each profile. The Clear button removes a
material's samples. An empty saved route removes its movement instructions.
To reset everything, close the app and rename settings.json. A damaged
settings file is left untouched. Start with a new file to restore saving.

Fieldhand has no network client and asks for no credentials. It uses visible
screen samples, the Windows foreground window and desktop input. Movement
timing is measured only while teaching. The log stays in memory.

The Python source and tests are included. To launch with live controls
disabled, run
    py -3 main.py --practice

To run the automated tests from the extracted Fieldhand folder, run
    py -3 -B -m unittest discover -s tests -v

The test suite uses simulated nodes and stand-ins for Windows calls. Live
input and server-specific behavior must be checked in your client.

REFERENCES

Node levels and cluster coordinates are optional hints. Server versions
can differ. These hints do not drive movement.

https://ffxiv.consolegameswiki.com/wiki/Miner_Node_Locations
https://ffxiv.consolegameswiki.com/wiki/Botanist_Node_Locations
https://ffxiv.consolegameswiki.com/wiki/Maple_Log
https://ffxiv.consolegameswiki.com/wiki/Ash_Log
https://ffxiv.consolegameswiki.com/wiki/Elm_Log
https://ffxiv.consolegameswiki.com/wiki/Moko_Grass
https://na.finalfantasyxiv.com/game_manual/operation/
https://na.finalfantasyxiv.com/lodestone/topics/detail/9356d16b030efd6e33a206087d811532980ef9cb
