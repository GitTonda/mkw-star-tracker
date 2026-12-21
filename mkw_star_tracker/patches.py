"""Opt-in Gecko codes that make Mario Kart Wii nicer to play without touching how it scores,
and custom (HD) textures. Each code is copied as published by its author, per disc region, except the
Mini-turbo Meter: stebler's speedometer with its number block rewritten (tools/mtmeter.py). They're
switched on or off in the game's own Dolphin settings file (see switch and dolphincfg.set_gecko).
Nothing here changes races, items or the hidden score, so Star Tracker's reads stay right.
"""
from __future__ import annotations

import re
from pathlib import Path

# Pretty Speedometer 2.0 by stebler: https://mariokartwii.com/showthread.php?tid=1730
# Draws your speed under the HUD, in the game's own font; 4:3, 16:9 and split-screen.
# It only adds a HUD control and reads the kart's speed: no race data is written.
SPEEDOMETER = {
    "RMCP01": [
        "C2857CA0 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "04857EDC 56B50630",
        "C25E88F0 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C2857F4C 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80846000",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27ED1D8 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809C 8063D728",
        "7C63FA14 88830B84",
        "3C60809C 806318F8",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C7814",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809C 80A5D728",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808063 618CDDB4",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25F8C88 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045F8D08 7C832378",
        "045F8D44 386DBFC4",
        "045CDDAC 2C14FFFF",
        "045CDDB0 4082000C",
    ],
    "RMCE01": [
        "C2836210 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "0483644C 56B50630",
        "C25D2204 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C28364BC 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80841C80",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27E392C 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809C 80638F68",
        "7C63FA14 88830B84",
        "3C60809C 8063D110",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C6CB4",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809C 80A58F68",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808060 618CC994",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25D83A4 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045D8424 7C832378",
        "045D8460 386DBFC4",
        "045C128C 2C14FFFF",
        "045C1290 4082000C",
    ],
    "RMCJ01": [
        "C285730C 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "04857548 56B50630",
        "C25E81CC 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C28575B8 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80845980",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27EC844 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809C 8063C788",
        "7C63FA14 88830B84",
        "3C60809C 80630958",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C7738",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809C 80A5C788",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808063 618CD420",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25F8564 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045F85E4 7C832378",
        "045F8620 386DBFC4",
        "045CD688 2C14FFFF",
        "045CD68C 4082000C",
    ],
    "RMCK01": [
        "C2846060 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "0484629C 56B50630",
        "C25D6A8C 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C284630C 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808037 80844020",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27DB598 00000021",
        "887E0081 2C030000",
        "408200F8 8BFE0190",
        "3C60809B 8063BD68",
        "7C63FA14 88830B84",
        "3C60809B 8063FF38",
        "80630020 5484103A",
        "7C63202E 80630000",
        "80630028 C0230020",
        "38610008 3880000D",
        "48000019 001A0800",
        "00010030 0025002E",
        "00320066 00000000",
        "7CA802A6 4CC63242",
        "3D808001 618C787C",
        "7D8903A6 4E800421",
        "38810010 387F0030",
        "3CA0809B 80A5BD68",
        "1CDF00F0 7CA53214",
        "80A500F4 2C050002",
        "41820008 38650020",
        "B064FFFE A0640000",
        "2C030000 41820038",
        "2C03002D 40820008",
        "3860246D 2C03002E",
        "40820008 3860246B",
        "38A3FFD0 28050009",
        "41810008 38652460",
        "B0640000 38840001",
        "4BFFFFC4 7FC3F378",
        "38810008 38A00000",
        "3D808062 618CC0CC",
        "7D8903A6 4E800421",
        "800100E4 00000000",
        "C25E70A8 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045E7128 7C832378",
        "045E7164 386DBFE4",
        "045BBD6C 2C14FFFF",
        "045BBD70 4082000C",
    ],
}

# Mini-turbo Meter: stebler's Pretty Speedometer with its number changed to the drift's charge, built by
# tools/mtmeter.py (the assembly and how it's made are there). Every block that adds and places the HUD
# element is the speedometer's own; only the per-frame block that writes the number is new. It reads the
# kart's drift state and charge (KartMove +0xFC..+0x101) and writes the percent to the next mini-turbo in
# the game's HUD digits and text colours. Same spot as the speedometer, so the two take turns.
MT_METER = {
    "RMCP01": [
        "C2857CA0 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "04857EDC 56B50630",
        "C25E88F0 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C2857F4C 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80846000",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27ED1D8 00000029",
        "887E0081 2C030000",
        "40820134 8BFE0190",
        "3C60809C 8063D728",
        "7C63FA14 88830B84",
        "3C60809C 806318F8",
        "80630020 5484103A",
        "7CC3202E 80660000",
        "80630028 80E60014",
        "80E70000 A90300FC",
        "A12300FE A1430100",
        "2C080001 41800060",
        "2C080003 41810058",
        "41820048 2C080002",
        "41820014 3BE00002",
        "1CC90064 3980010E",
        "4800001C 3BE00021",
        "38C00064 2C070000",
        "40820034 1CCA0064",
        "3980012C 7CC66396",
        "2C060063 40810020",
        "38C00063 48000018",
        "3BE00013 38C00064",
        "4800000C 3BE00008",
        "38C00000 38610008",
        "3880000D 48000015",
        "001A0800 00010002",
        "00250064 00000000",
        "7CA802A6 4CC63182",
        "3D808001 618C7814",
        "7D8903A6 4E800421",
        "B3E1000E 38810010",
        "A0640000 2C030000",
        "41820020 38A3FFD0",
        "28050009 41810008",
        "38652460 B0640000",
        "38840002 4BFFFFDC",
        "7FC3F378 38810008",
        "38A00000 3D808063",
        "618CDDB4 7D8903A6",
        "4E800421 800100E4",
        "60000000 00000000",
        "C25F8C88 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045F8D08 7C832378",
        "045F8D44 386DBFC4",
        "045CDDAC 2C14FFFF",
        "045CDDB0 4082000C",
    ],
    "RMCE01": [
        "C2836210 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "0483644C 56B50630",
        "C25D2204 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C28364BC 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80841C80",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27E392C 00000029",
        "887E0081 2C030000",
        "40820134 8BFE0190",
        "3C60809C 80638F68",
        "7C63FA14 88830B84",
        "3C60809C 8063D110",
        "80630020 5484103A",
        "7CC3202E 80660000",
        "80630028 80E60014",
        "80E70000 A90300FC",
        "A12300FE A1430100",
        "2C080001 41800060",
        "2C080003 41810058",
        "41820048 2C080002",
        "41820014 3BE00002",
        "1CC90064 3980010E",
        "4800001C 3BE00021",
        "38C00064 2C070000",
        "40820034 1CCA0064",
        "3980012C 7CC66396",
        "2C060063 40810020",
        "38C00063 48000018",
        "3BE00013 38C00064",
        "4800000C 3BE00008",
        "38C00000 38610008",
        "3880000D 48000015",
        "001A0800 00010002",
        "00250064 00000000",
        "7CA802A6 4CC63182",
        "3D808001 618C6CB4",
        "7D8903A6 4E800421",
        "B3E1000E 38810010",
        "A0640000 2C030000",
        "41820020 38A3FFD0",
        "28050009 41810008",
        "38652460 B0640000",
        "38840002 4BFFFFDC",
        "7FC3F378 38810008",
        "38A00000 3D808060",
        "618CC994 7D8903A6",
        "4E800421 800100E4",
        "60000000 00000000",
        "C25D83A4 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045D8424 7C832378",
        "045D8460 386DBFC4",
        "045C128C 2C14FFFF",
        "045C1290 4082000C",
    ],
    "RMCJ01": [
        "C285730C 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "04857548 56B50630",
        "C25E81CC 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C28575B8 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808038 80845980",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27EC844 00000029",
        "887E0081 2C030000",
        "40820134 8BFE0190",
        "3C60809C 8063C788",
        "7C63FA14 88830B84",
        "3C60809C 80630958",
        "80630020 5484103A",
        "7CC3202E 80660000",
        "80630028 80E60014",
        "80E70000 A90300FC",
        "A12300FE A1430100",
        "2C080001 41800060",
        "2C080003 41810058",
        "41820048 2C080002",
        "41820014 3BE00002",
        "1CC90064 3980010E",
        "4800001C 3BE00021",
        "38C00064 2C070000",
        "40820034 1CCA0064",
        "3980012C 7CC66396",
        "2C060063 40810020",
        "38C00063 48000018",
        "3BE00013 38C00064",
        "4800000C 3BE00008",
        "38C00000 38610008",
        "3880000D 48000015",
        "001A0800 00010002",
        "00250064 00000000",
        "7CA802A6 4CC63182",
        "3D808001 618C7738",
        "7D8903A6 4E800421",
        "B3E1000E 38810010",
        "A0640000 2C030000",
        "41820020 38A3FFD0",
        "28050009 41810008",
        "38652460 B0640000",
        "38840002 4BFFFFDC",
        "7FC3F378 38810008",
        "38A00000 3D808063",
        "618CD420 7D8903A6",
        "4E800421 800100E4",
        "60000000 00000000",
        "C25F8564 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045F85E4 7C832378",
        "045F8620 386DBFC4",
        "045CD688 2C14FFFF",
        "045CD68C 4082000C",
    ],
    "RMCK01": [
        "C2846060 00000002",
        "7C63F214 83E1001C",
        "60000000 00000000",
        "0484629C 56B50630",
        "C25D6A8C 00000006",
        "4E800421 80930000",
        "3CA0636F 60A5696E",
        "7C042800 40820014",
        "3C804370 90830190",
        "38800020 B0830198",
        "60000000 00000000",
        "C284630C 0000001A",
        "72A00001 408200BC",
        "7CA802A6 4800003D",
        "4358C30C C30CC365",
        "436CC365 436CC336",
        "41D0C343 42DC42DC",
        "C2D2C2D2 4398C366",
        "C366C3A6 43ACC3A6",
        "43ACC33E 41C8C347",
        "42E642E6 C2E6C2E6",
        "7C6802A6 88810016",
        "3884FFCF 7C848A14",
        "5484083C 7C632214",
        "3C808037 80844020",
        "80840058 1C84001C",
        "7C632214 A0830000",
        "B094001C A083000E",
        "B0940020 807400BC",
        "80630014 80630010",
        "3C803E80 90830040",
        "90830044 38800002",
        "988300FC 3865006C",
        "2C150000 4182000C",
        "3865FF94 62B50001",
        "7C6803A6 4E800020",
        "98140081 38600208",
        "60000000 00000000",
        "C27DB598 00000029",
        "887E0081 2C030000",
        "40820134 8BFE0190",
        "3C60809B 8063BD68",
        "7C63FA14 88830B84",
        "3C60809B 8063FF38",
        "80630020 5484103A",
        "7CC3202E 80660000",
        "80630028 80E60014",
        "80E70000 A90300FC",
        "A12300FE A1430100",
        "2C080001 41800060",
        "2C080003 41810058",
        "41820048 2C080002",
        "41820014 3BE00002",
        "1CC90064 3980010E",
        "4800001C 3BE00021",
        "38C00064 2C070000",
        "40820034 1CCA0064",
        "3980012C 7CC66396",
        "2C060063 40810020",
        "38C00063 48000018",
        "3BE00013 38C00064",
        "4800000C 3BE00008",
        "38C00000 38610008",
        "3880000D 48000015",
        "001A0800 00010002",
        "00250064 00000000",
        "7CA802A6 4CC63182",
        "3D808001 618C787C",
        "7D8903A6 4E800421",
        "B3E1000E 38810010",
        "A0640000 2C030000",
        "41820020 38A3FFD0",
        "28050009 41810008",
        "38652460 B0640000",
        "38840002 4BFFFFDC",
        "7FC3F378 38810008",
        "38A00000 3D808062",
        "618CC0CC 7D8903A6",
        "4E800421 800100E4",
        "60000000 00000000",
        "C25E70A8 00000003",
        "2C040000 4080000C",
        "7C832378 4E800020",
        "80A30010 00000000",
        "045E7128 7C832378",
        "045E7164 386DBFE4",
        "045BBD6C 2C14FFFF",
        "045BBD70 4082000C",
    ],
}

# No Sun Filter [Anarion]: https://mariokartwii.com/showthread.php?tid=174
NO_SUN_FILTER = {
        "RMCE01": ["002572BF 00000000"],
        "RMCP01": ["002575DF 00000000"],
        "RMCJ01": ["00256F7F 00000000"],
        "RMCK01": ["0025739F 00000000"],
    }

# No Sun Glare [Anarion]: https://mariokartwii.com/showthread.php?tid=760
NO_SUN_GLARE = {
        "RMCE01": ["04547D24 48000060", "04546154 4082000C"],
        "RMCP01": ["0454D260 48000060", "0454B690 4082000C"],
        "RMCJ01": ["0454CBE0 48000060", "0454B010 4082000C"],
        "RMCK01": ["0453B2B8 48000060", "045396E8 4082000C"],
    }

# No Background Blur [davidevgen]: https://mariokartwii.com/showthread.php?tid=485
NO_BG_BLUR = {
        "RMCE01": ["04257E64 30000000"],
        "RMCP01": ["04258184 30000000"],
        "RMCJ01": ["04257B24 30000000"],
        "RMCK01": ["04257F44 30000000"],
    }

# No Fog [Ro]: https://mariokartwii.com/showthread.php?tid=2106
NO_FOG = {
        "RMCE01": ["045A30C8 4E800020"],
        "RMCP01": ["045ADFF0 4E800020"],
        "RMCJ01": ["045AD970 4E800020"],
        "RMCK01": ["0459C048 4E800020"],
    }

# No Lightning Flash v2 [Ro]: https://mariokartwii.com/showthread.php?tid=2101
NO_LIGHTNING_FLASH = {
        "RMCE01": ["04549C74 4E800020"],
        "RMCP01": ["0454F1B0 4E800020"],
        "RMCJ01": ["0454EB30 4E800020"],
        "RMCK01": ["0453D208 4E800020"],
    }

# Disable Camera Shake [Sponge]: https://mariokartwii.com/showthread.php?tid=2358
NO_CAMERA_SHAKE = {
        "RMCE01": ["0459EA08 4E800020"],
        "RMCP01": ["045A9A40 4E800020"],
        "RMCJ01": ["045A93C0 4E800020"],
        "RMCK01": ["04597A98 4E800020"],
    }

# No Background Music [davidevgen]: https://mariokartwii.com/showthread.php?tid=45
NO_MUSIC = {
        "RMCE01": ["0489D940 30000000"],
        "RMCP01": ["048A1D48 30000000"],
        "RMCJ01": ["048A0EA8 30000000"],
        "RMCK01": ["048901A8 30000000"],
    }

# Disable Opening Camera [2325]: https://mariokartwii.com/showthread.php?tid=2605
SKIP_FLYOVER = {
        "RMCE01": ["0459C468 480000AC"],
        "RMCP01": ["045A74A0 480000AC"],
        "RMCJ01": ["045A6E20 480000AC"],
        "RMCK01": ["045954F8 480000AC"],
    }

PATCHES = [
    {"id": "speedometer", "name": "Pretty Speedometer", "author": "stebler", "cat": "race", "glyph": "speedo",
     "title": "Speedometer in the race HUD",
     "why": "Shows your speed in the corner of the screen during races, in the game's own lettering. "
            "Handy for feeling where mini-turbos and boosts really pay.",
     "source": "https://mariokartwii.com/showthread.php?tid=1730", "codes": SPEEDOMETER, "excludes": ["mt_meter"]},
    {"id": "mt_meter", "name": "Mini-turbo Meter", "author": "stebler, Star Tracker", "cat": "race", "glyph": "spark",
     "title": "Mini-turbo meter in the race HUD",
     "why": "While you drift, a number in the game's own lettering counts to the next mini-turbo: white up to the "
            "blue one, then blue up to the orange one, and orange when it's ready. Built on the speedometer, "
            "in the same spot: getting one takes the other off. Meant for offline play.",
     "source": "https://mariokartwii.com/showthread.php?tid=1730", "codes": MT_METER, "excludes": ["speedometer"]},
    {"id": "no_sun_filter", "name": "No Sun Filter", "author": "Anarion", "cat": "look", "glyph": "sun",
     "title": "No sun filter",
     "why": "Removes the warm yellow haze over the sunny courses, for clean, true colours.",
     "source": "https://mariokartwii.com/showthread.php?tid=174", "codes": NO_SUN_FILTER},
    {"id": "no_sun_glare", "name": "No Sun Glare", "author": "Anarion", "cat": "look", "glyph": "glare",
     "title": "No sun glare",
     "why": "Removes the lens flare and glare when you drive towards the sun.",
     "source": "https://mariokartwii.com/showthread.php?tid=760", "codes": NO_SUN_GLARE},
    {"id": "no_bg_blur", "name": "No Background Blur", "author": "davidevgen", "cat": "look", "glyph": "blur",
     "title": "Sharp backgrounds",
     "why": "The blurry far-away scenery on most courses becomes sharp and clear.",
     "source": "https://mariokartwii.com/showthread.php?tid=485", "codes": NO_BG_BLUR},
    {"id": "no_fog", "name": "No Fog", "author": "Ro", "cat": "look", "glyph": "fog",
     "title": "No fog",
     "why": "Courses have no fog, so you see further down the track.",
     "source": "https://mariokartwii.com/showthread.php?tid=2106", "codes": NO_FOG},
    {"id": "no_lightning_flash", "name": "No Lightning Flash v2", "author": "Ro", "cat": "look", "glyph": "flash",
     "title": "No lightning flash",
     "why": "The screen no longer flashes white when someone uses the Lightning. Easier on the eyes.",
     "source": "https://mariokartwii.com/showthread.php?tid=2101", "codes": NO_LIGHTNING_FLASH},
    {"id": "no_camera_shake", "name": "Disable Camera Shake", "author": "Sponge", "cat": "look", "glyph": "shake",
     "title": "No camera shake",
     "why": "The screen stops shaking from POW Blocks and Bob-omb explosions.",
     "source": "https://mariokartwii.com/showthread.php?tid=2358", "codes": NO_CAMERA_SHAKE},
    {"id": "no_music", "name": "No Background Music", "author": "davidevgen", "cat": "sound", "glyph": "music",
     "title": "No music",
     "why": "Turns off the course, menu and online music. Sound effects and voices stay, so you can play your own music.",
     "source": "https://mariokartwii.com/showthread.php?tid=45", "codes": NO_MUSIC},
    {"id": "skip_flyover", "name": "Disable Opening Camera", "author": "2325", "cat": "race", "glyph": "flyover",
     "title": "Skip the course fly-over",
     "why": "No camera tour of the course before each race: straight to the countdown.",
     "source": "https://mariokartwii.com/showthread.php?tid=2605", "codes": SKIP_FLYOVER},
]

# Online play on WiiLink WFC, the free community server that supports Dolphin. Its code is a small
# loader that fetches the rest from WiiLink's server, so we download the current one when the player
# presses Get, from WiiLink's own page (https://wfc.wiilink.ca/online/mariokartwii), per disc region.
WIILINK = {"id": "wiilink", "name": "WiiLink WFC", "author": "WiiLink Team", "cat": "online", "glyph": "globe",
           "title": "Play online (WiiLink WFC)",
           "why": "Nintendo's online servers closed in 2014. WiiLink WFC is a free community server that brings "
                  "online races back. On Dolphin it needs your own Wii or Wii U: WiiLink checks every emulator "
                  "player against keys dumped from their console.",
           "source": "https://wfc.wiilink.ca/online/mariokartwii", "guide": "https://wfc.wiilink.ca/dolphin",
           "url": "https://wfc.wiilink.ca/patches/{id3}D00.txt"}

# Your own copy of WiiLink's open-source server (github.com/WiiLink24/wfc-server), for playing with friends.
# Its admin builds WiiLink's patcher (github.com/WiiLink24/wfc-patcher-wii) for their domain and puts the codes
# at https://<server>/patches/; the server can let Dolphin in without a console's keys.
PRIVATE = {"id": "private_wfc", "name": "Private WFC", "author": "WiiLink Team, self-hosted",
           "source": "https://github.com/WiiLink24/wfc-server",
           "url": "https://{server}/patches/{id3}D00.txt"}


def clean_server(addr: str) -> str:
    """A private server's address as typed (maybe with https:// or a slash) -> its bare host name."""
    host = str(addr or "").strip().lower()
    host = re.sub(r"^[a-z]+://", "", host).split("/")[0].strip(".")
    if not re.fullmatch(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        raise ValueError("That doesn't look like a server address (for example wfc.example.com).")
    return host


CERTS = ("clientca.pem", "clientcakey.pem", "rootca.pem")


def wii_root(paths) -> Path:
    """Dolphin's emulated Wii storage (its NAND)."""
    wii = paths.game_settings.parent / "Wii"
    try:   # Dolphin lets you move the Wii folder: Config > Paths > Wii NAND Root
        import configparser
        ini = configparser.ConfigParser(strict=False, interpolation=None)
        ini.read(paths.config / "Dolphin.ini", encoding="utf-8")
        custom = ini.get("General", "NANDRootPath", fallback="").strip()
        if custom:
            wii = Path(custom)
    except (OSError, configparser.Error):
        pass
    return wii


def wii_certs_ready(paths) -> bool:
    """Nintendo's SSL certificates, which every online service needs. Dolphin puts them in its Wii
    folder when it performs a system update (Tools > Perform Online System Update); without them the
    game stops with error 20100 ("Unable to connect to the Internet")."""
    return all((wii_root(paths) / c).is_file() for c in CERTS)


def console_imported(paths) -> bool:
    """Dolphin writes the console's keys.bin into its Wii folder when it imports a BootMii NAND
    backup (DiscIO/NANDImporter.cpp, ExportKeys). WiiLink needs that on emulators (error 22001)."""
    return (wii_root(paths) / "keys.bin").is_file()


NAND_BIN_SIZE = (0x800 + 0x40) * 0x40000   # a BootMii nand.bin, as Dolphin checks it
NAND_KEYS_SIZE = 0x400                     # newer BootMii backups have keys.bin appended


def nand_backups(folder: Path, depth: int = 2) -> list[dict]:
    """BootMii NAND backups in a folder (Downloads) and its subfolders: Dolphin imports them itself."""
    out = []

    def walk(d: Path, level: int):
        try:
            entries = list(d.iterdir())
        except OSError:
            return
        for e in entries:
            try:
                if e.is_file() and e.suffix.lower() == ".bin" and e.stat().st_size in (NAND_BIN_SIZE, NAND_BIN_SIZE + NAND_KEYS_SIZE):
                    keys = e.stat().st_size == NAND_BIN_SIZE + NAND_KEYS_SIZE or (e.parent / "keys.bin").is_file()
                    out.append({"path": str(e), "name": e.name, "folder": str(e.parent), "keys": keys})
                elif e.is_dir() and level < depth and not e.name.startswith("."):
                    walk(e, level + 1)
            except OSError:
                continue
    walk(folder, 0)
    return out[:3]


def fetch_wiilink(game_id: str, get=None, server: str | None = None) -> list[str]:
    """WiiLink's current loader code for this disc (or a private server's), checked line by line."""
    import urllib.request
    url = (PRIVATE["url"].format(server=clean_server(server), id3=game_id[:4]) if server
           else WIILINK["url"].format(id3=game_id[:4]))
    if get is None:
        req = urllib.request.Request(url, headers={"User-Agent": "StarTracker"})
        with urllib.request.urlopen(req, timeout=20) as r:   # noqa: S310 - fixed https URL
            get = r.read(64_000).decode("ascii", "replace")
    lines = [ln.strip().upper() for ln in get.splitlines() if ln.strip()]
    if not lines or len(lines) > 2000 or not all(re.fullmatch(r"[0-9A-F]{8} [0-9A-F]{8}", ln) for ln in lines):
        raise ValueError(("The server's" if server else "WiiLink's") + " download didn't look like a Gecko code. Try again later.")
    return lines

# Custom textures: Dolphin looks in <user>/Load/Textures/<game id> first, then <first 3 letters>.
TEXTURE_PACKS = [
    {"name": "Mario Kart Wii texture pack (Game Restorers)", "url": "https://sites.google.com/view/anton-retro/guides/pc/mario-kart-wii-texture-pack"},
    {"name": "Mario Kart Wii HD Remaster (Dolphin forums)", "url": "https://forums.dolphin-emu.org/Thread-mario-kart-wii-hd-remaster"},
]


def links() -> set[str]:
    """Every page the shop may open."""
    return {p["source"] for p in PATCHES} | {t["url"] for t in TEXTURE_PACKS} | {WIILINK["source"], WIILINK["guide"], PRIVATE["source"]}


def by_id(pid: str) -> dict | None:
    return next((p for p in PATCHES if p["id"] == pid), None)


def switch(game_ini_text: str, pid: str, game_id: str, on: bool) -> str:
    """The game's settings file with one patch switched on or off. Switching on takes off the patches it
    excludes (codes that hook the same spots in the game would fight over them)."""
    from .dolphincfg import set_gecko
    p = by_id(pid)
    if p is None or game_id not in p["codes"]:
        return game_ini_text
    text = game_ini_text
    if on:
        for other in p.get("excludes", []):
            o = by_id(other)
            if o is not None:
                text = set_gecko(text, o["name"], o["author"], [], False)
    return set_gecko(text, p["name"], p["author"], p["codes"][game_id], on)


def status(game_ini_text: str, game_id: str) -> list[dict]:
    """Each patch for this disc, with whether it's on."""
    from .dolphincfg import gecko_state
    _, enabled = gecko_state(game_ini_text)
    return [{"id": p["id"], "title": p["title"], "why": p["why"], "author": p["author"], "source": p["source"],
             "cat": p["cat"], "glyph": p["glyph"], "on": p["name"] in enabled, "available": game_id in p["codes"]}
            for p in PATCHES]


def texture_dirs(load_dir: Path, game_id: str) -> list[Path]:
    return [load_dir / "Textures" / game_id, load_dir / "Textures" / game_id[:3]]


def textures_installed(load_dir: Path, game_id: str) -> int:
    """How many texture files Dolphin would find for this game (0: no pack)."""
    n = 0
    for d in texture_dirs(load_dir, game_id):
        if d.is_dir():
            n += sum(1 for f in d.rglob("*") if f.suffix.lower() in (".png", ".dds"))
    return n


# ---------- installing a pack the player downloaded ----------
IMAGE_EXT = (".png", ".dds")
MARKER = ".star-tracker-pack.json"
_GAME_DIRS = {"rmc", "rmce01", "rmcp01", "rmcj01", "rmck01"}


class PackError(Exception):
    pass


def _plan(names: list[str]) -> list[tuple[str, str]]:
    """(name in the pack, path under the game's texture folder) for every texture.
    Packs put their textures under RMC/, RMCE01/, textures/RMC/ (Dolphin resource packs) or a folder
    of their own name: keep what's below the game-id folder, or below the folder all textures share."""
    imgs = [n.replace("\\", "/") for n in names if n.lower().endswith(IMAGE_EXT) and not n.endswith("/")]
    imgs = [n for n in imgs if "__MACOSX/" not in n]
    if not imgs:
        raise PackError("No textures (.png or .dds files) in it. Is this a Dolphin texture pack?")
    out = []
    for n in imgs:
        parts = [p for p in n.split("/") if p]
        cut = next((i + 1 for i, p in enumerate(parts) if p.lower() in _GAME_DIRS), None)
        out.append((n, parts, cut))
    if all(c is not None for _, _, c in out):
        rel = [(n, "/".join(p[c:])) for n, p, c in out]
    else:   # strip the folders every texture sits in
        common = 0
        first = out[0][1]
        while common < len(first) - 1 and all(len(p) > common + 1 and p[common] == first[common] for _, p, _ in out):
            common += 1
        rel = [(n, "/".join(p[common:])) for n, p, _ in out]
    for _, r in rel:   # never outside the texture folder
        if not r or r.startswith("/") or any(x in ("..", "") for x in r.split("/")):
            raise PackError(f"The pack has a file with a path that isn't safe to unpack: {r!r}")
    return rel


def install_pack(src: Path, dest: Path, progress=lambda done, total: None) -> int:
    """Unpack a texture pack (a .zip, or an unzipped folder) into `dest` (Load/Textures/<game id>).
    Textures already there that Star Tracker didn't put there are moved aside, not deleted.
    Returns how many textures were installed."""
    import json
    import shutil
    import time
    import zipfile
    src = Path(src)
    if src.is_dir():
        files = {str(f.relative_to(src)).replace("\\", "/"): f for f in src.rglob("*") if f.is_file()}
        plan = _plan(list(files))
        read = lambda n: files[n].read_bytes()  # noqa: E731
        zf = None
    elif zipfile.is_zipfile(src):
        zf = zipfile.ZipFile(src)
        plan = _plan(zf.namelist())
        read = zf.read
    else:
        raise PackError("That isn't a .zip file or a folder. Unzip .rar or .7z packs first, then pick the folder.")
    try:
        if dest.exists() and any(dest.iterdir()):
            if (dest / MARKER).exists():
                shutil.rmtree(dest)
            else:
                dest.rename(dest.with_name(f"{dest.name}.before-star-tracker-{time.strftime('%Y%m%d-%H%M%S')}"))
        tmp = dest.with_name(dest.name + ".installing")
        if tmp.exists():
            shutil.rmtree(tmp)
        for i, (name, rel) in enumerate(plan):
            out = tmp / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(read(name))
            if i % 50 == 0:
                progress(i, len(plan))
        (tmp / MARKER).write_text(json.dumps({"source": src.name, "textures": len(plan),
                                              "installed": time.strftime("%Y-%m-%d %H:%M")}))
        if dest.exists():
            dest.rmdir()
        tmp.rename(dest)
    finally:
        if zf is not None:
            zf.close()
    progress(len(plan), len(plan))
    return len(plan)


def installed_pack(dest: Path) -> dict | None:
    """What Star Tracker installed there, if it did."""
    import json
    try:
        return json.loads((dest / MARKER).read_text())
    except (OSError, ValueError):
        return None


def remove_pack(dest: Path) -> bool:
    """Remove a pack Star Tracker installed (only that: a folder without its marker is left alone)."""
    import shutil
    if installed_pack(dest) is None:
        return False
    shutil.rmtree(dest)
    return True


_found_cache: dict[tuple[str, float, int], bool] = {}


def looks_like_pack(zip_path: Path) -> bool:
    """A finished .zip with Mario Kart Wii textures in it (an RMC folder or Dolphin's tex1_ names)."""
    import zipfile
    try:
        st = zip_path.stat()
    except OSError:
        return False
    key = (str(zip_path), st.st_mtime, st.st_size)
    if key not in _found_cache:
        ok = False
        try:
            if zipfile.is_zipfile(zip_path):   # a download still running has no central directory yet
                with zipfile.ZipFile(zip_path) as z:
                    names = z.namelist()
                _plan(names)
                low = [n.lower() for n in names]
                ok = any(("rmc" in p) for n in low for p in n.split("/")[:-1]) or \
                    sum(1 for n in low if n.rsplit("/", 1)[-1].startswith("tex1_")) >= 20
        except (OSError, PackError, ValueError, zipfile.BadZipFile):
            ok = False
        _found_cache[key] = ok
    return _found_cache[key]


def packs_in(folder: Path, limit: int = 3) -> list[Path]:
    """Texture pack zips sitting in a folder (Downloads), newest first."""
    try:
        zips = sorted((p for p in folder.iterdir() if p.suffix.lower() == ".zip" and p.is_file()),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:40]
    except OSError:
        return []
    return [p for p in zips if looks_like_pack(p)][:limit]
