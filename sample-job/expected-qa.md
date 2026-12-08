# Example questions and expected answers (EXAMPLE DATA)

These show the citation and GUESS rules. Each answer is what the job's Docs bot
should say after the docs lookup.

## Q1. How many microphone inputs does the DSP have?
**A:** 8 analog mic/line inputs on Euroblock connectors.
VERIFIED (EA-DSP8 User Manual, page 4).

## Q2. How is echo cancellation set up on the DSP?
**A:** Acoustic echo cancellation is enabled per input and uses the far-end
reference.
VERIFIED (EA-DSP8 User Manual, page 12).

## Q3. Which switch port is the DSP plugged into?
**A:** Not found in job docs. The scope and drawing notes do not list switch
ports or network addresses. Logged to missing-docs.

## Q4. How many preset positions can the camera store?
**A:** Up to 16 preset positions.
VERIFIED (EC-PTZ20 User Manual, page 14).

## Q5. How does the wireless presentation receiver connect to the switcher?
**A (job fact):** The drawing notes show WP-01 going to SW-01 input 3 over HDMI.
VERIFIED (drawing notes, sheet EX-AV-02).
**A (device detail):** No manual for EV-CAST1 is in the library, so nothing can
be cited about its settings.
GUESS: it behaves like other wireless presentation receivers and outputs HDMI.
Every guess names its basis (manufacturer docs, standards bodies, etc.), and with no source it says "no source, training only". Check: get the EV-CAST1
quick start guide from the manufacturer.

## Q6. Is the amplifier 70V capable?
**A:** The drawing notes say AMP-01 feeds SPK-01 to SPK-06 on a 70V speaker line
(drawing notes, sheet EX-AV-02), and the ceiling speaker supports 70V/100V
(VERIFIED, EA-CS6 Spec Sheet, page 1).
No amplifier manual is in the library.
GUESS: the amplifier supports 70V output. Every guess names its basis (manufacturer docs, standards bodies, etc.), and with no source it says "no source, training only". Check: get the EA-AMP2 spec sheet.

## Q7 (asked of a master advisor). What is IGMP snooping for?
**A (Network Engineer, shared advisor):** IGMP snooping lets a switch forward
multicast traffic only to ports that asked for it. For this switch, IGMP
snooping is enabled per VLAN (VERIFIED, EN-SW8P Config Guide, page 11).
The advisor holds no job memory; the job facts came from the job's Docs bot.
