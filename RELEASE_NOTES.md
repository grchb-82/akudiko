# DODENA AKUDIKO — Integration 0.3.7

## Fixed
- **Open vocabulary is always named.** The learning tasks now contain all cards that are still open today, not only those that DODENA MATHEMARCH has assigned to today's plan. This also applies on rest days and when the learning time is used up.
- **All numbers of cards come from MATHEMARCH.** With a daily limit of 30 and 50 cards in phase6, AKUDIKO names 30. After ten practiced cards it names 20.
- **Missing data is no longer reported as "nothing open".** AKUDIKO says that it cannot read the vocabulary or the task list.
- **The MATHEMARCH device itself no longer counts as a child** in the learning plan.

## New
- "Was ist bei Lukas noch offen?", "Welche Aufgaben sind noch offen?" and "Welche Vokabeln hat Lukas noch offen?" are answered without a language model.

## Upgrade notes
- Install DODENA MATHEMARCH 0.2.4 together with this version and restart Home Assistant. Devices with firmware 0.3.5 do not need to be flashed.
- "Wie viele Vokabeln sind fällig?" now also names the open cards of MATHEMARCH.
