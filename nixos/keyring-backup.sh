# Packaged by writeShellApplication with errexit, nounset and pipefail.
umask 077
source_dir="$HOME/.local/share/keyrings"
root="$HOME/.local/state/poppyos/keyring-backups"
if [[ $EUID == 0 || ! -t 0 || ! -t 2 ]]; then
  echo "Run as the desktop owner in a private terminal." >&2
  exit 1
fi
if [[ ! -f $source_dir/login.keyring || ! -f $source_dir/Default_Keyring.keyring ||
      -L $source_dir || -L $source_dir/login.keyring || -L $source_dir/Default_Keyring.keyring ]]; then
  echo "Expected the original Login and Default Keyring files. Stop and check the collections." >&2
  exit 1
fi
install -d -m 700 "$root"
dest=$(mktemp -d "$root/backup.XXXXXXXX")
archive="$dest/keyrings.tar.age"
snapshot() {
  tar --format=gnu --sort=name -C "$source_dir/.." -cf - keyrings
}
echo "Keep this backup passphrase offline. Enter it again when asked to verify."
snapshot | age --passphrase -o "$archive"
decrypted=$(age --decrypt "$archive" | sha256sum)
live=$(snapshot | sha256sum)
if [[ $decrypted != "$live" ]]; then
  echo "Keyrings changed or verification failed. Close apps and retry." >&2
  exit 1
fi
sha256sum < "$archive" > "$dest/verified.sha256"
echo "Verified encrypted backup in $dest"
