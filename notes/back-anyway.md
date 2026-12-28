kind: better
where: update-back

An update that fails leaves the mentat you had
mentat now installs the new version in a side folder first and starts it there. Only then does it replace the old one.
- `mentat update --back` also works when the new version is broken. The version before stays on your disk for it.
