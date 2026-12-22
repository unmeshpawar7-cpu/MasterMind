# Spec: CR-31 · Do not contact

Status: agreed with the product owner · Owner: the participant · Code: src/app/notices

## Purpose

Some customer names must not receive notices. Ops keep them in config/no_contact.txt; names may differ in capitals and spaces.

## Acceptance criteria

1. Given config/no_contact.txt lists `Northwind`, when notices are built for 2027-03-20, then no notice goes to `Northwind`.
2. Given the file lists `  NORTHWIND  ` (other capitals, spaces), when notices are built, then there are 20 notices instead of 26.
3. Given the file is missing, when notices are built, then there are 26 notices, as before.
4. Given the file has blank lines, when notices are built, then the blank lines skip nobody (26 notices with only blank lines).

## Out of scope

- Partial name matches ("Zen" does not match "Zen Office").
- A user interface for editing the list.

## Open questions

- Exact names only, or partial matches? Product owner: exact names, ignoring capitals and surrounding spaces.
