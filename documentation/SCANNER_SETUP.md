# RFID / EID Scanner Setup & Multi-Reader Support

`sheepBook` automatically detects and connects to any paired Bluetooth EID stick or pocket reader over Bluetooth Serial (RFCOMM Channel 1)—no code changes required when switching wands.

## Supported Readers (Auto-Detected)
Any paired Bluetooth device whose name includes one of these keywords connects automatically:
- **Gallagher:** HR4, HR5 (`hr4`, `hr5`, `gallagher`)
- **Allflex:** RS420, LPR (`rs420`, `lpr`, `allflex`)
- **Tru-Test:** XRS2, SRS2 (`xrs`, `srs`, `tru-test`, `trutest`)
- **Datamars / Shearwell:** Gesreader, Shearwell (`datamars`, `gesreader`, `shearwell`)
- **Generic EID Wands:** Any reader with `rfid`, `eid`, `reader`, or `wand` in its Bluetooth name

Country prefixes (`982`, `CA`), spaces, and line breaks are stripped automatically across all brands.

---

## Step 1: Pair a New Reader to the Server Computer (One-Time Setup)
Before `sheepBook` can connect to a reader, that reader must be paired with the Linux computer running `app.py`.

1. Turn on your EID reader and put it in Bluetooth discoverable/pairing mode.
2. Open a terminal on the Linux laptop running `sheepBook` and launch `bluetoothctl`:
   ```bash
   bluetoothctl
   ```
3. Inside `bluetoothctl`, scan, pair, trust, and exit:
   ```text
   power on
   agent on
   scan on
   # Wait for your reader's MAC address (e.g., 00:11:22:33:44:55) to appear, then run:
   pair 00:11:22:33:44:55
   trust 00:11:22:33:44:55
   scan off
   quit
   ```
   *(If prompted for a PIN during pairing, enter `0000` or `1234`—standard for Gallagher, Allflex, and Tru-Test wands.)*

---

## Step 2: Using the Reader in `sheepBook`
1. Make sure `python app.py` is running on the laptop.
2. Power on whichever paired reader you want to use in the barn.
3. Within ~4 seconds, the top-right status pill in `sheepBook` changes from `○ Reader Offline` to `● <Reader Name>` (for example, `● Gallagher HR4`).
4. Scan tags normally in **Flock** or **Movements**—each trigger pull sends the EID number straight to your phone or laptop screen.
