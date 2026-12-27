# Selah Bible for Arch Linux and Omarchy

Install the Full edition using the signed Selah channel. If the [channel page](https://adambculler.github.io/selah-bible/) does not list a release, wait before adding it. This procedure adds a third-party repository and trusts its signing identity for packages system-wide. Review the configuration and verify the signing identity independently before proceeding. Only use this method if you trust the publisher. The package is `selah-bible`, not `selah-bin`.

## One-time setup

On a current Arch system with an initialized pacman keyring, download the public certificate into a fresh directory and check its pinned digest before importing. Stop if a step fails. Do not skip signature checks.

```bash
(
  set -eu
  work=$(mktemp -d)
  cd "$work"
  curl -fSsL --proto '=https' --proto-redir '=https' https://adambculler.github.io/selah-bible/selah.asc -o selah.asc
  printf '%s  selah.asc\n' 478ae3a575932b48aca9bee0fea04e33de05462db2f913d2fe189189694c2804 | sha256sum -c -
  id=$(gpg --batch --show-keys --with-colons selah.asc | awk -F: '$1=="fpr" {print $10;exit}')
  test -n "$id"
  sudo pacman-key --add selah.asc
  sudo pacman-key --lsign-key "$id"
)
```

Use `sudoedit /etc/pacman.conf` and add this block once at the end, after the official repositories:

```ini
[selah-bible]
SigLevel = PackageRequired DatabaseRequired TrustedOnly
CacheServer = https://github.com/adambculler/selah-bible/releases/latest/download
Server = https://adambculler.github.io/selah-bible
```

Run `sudo pacman -Syu selah-bible/selah-bible`. This also updates the system. Open **Selah Bible** or try `selah-bible --lookup John 3:16`. Future releases arrive through Omarchy's normal system update or `sudo pacman -Syu`.

## Removal or service outage

Remove the application with `sudo pacman -R selah-bible`. Remove only the Selah block from `/etc/pacman.conf` and remove the dedicated signing identity with `sudo pacman-key --delete` followed by its verified full fingerprint. Your library remains in your personal data directory. During an outage, temporarily comment out all four lines of the Selah block to update the rest of the system. Never disable package or database verification.
