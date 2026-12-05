---
name: verifiera
description: "Kolla resultatet mot samma kommando eller samma fråga innan du säger att det är klart. Använd när ett steg påstås vara fixat, klart eller sant."
triggers: ["verifiera", "klart", "stämmer", "kolla", "verify"]
allowed-tools: ["shell", "read_file", "grep", "web_fetch"]
---

# verifiera

Säg inte att det är klart förrän samma kontroll som visade problemet har körts igen.

1. Namnge kontrollen: kommandot, testet eller sidan.
2. Kör den. Läs utdatan.
3. Stämmer den med påståendet, säg klart och citera raden. Annars är det inte klart.

En sökning är verifierad när en träfflänk har lästs. En kodändring är verifierad när kommandot som fallerade har körts om. Ett klick är verifierat när `computer` action `see` visar det nya läget.
