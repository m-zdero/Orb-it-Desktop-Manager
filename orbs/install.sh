#!/usr/bin/env bash
# Install the `orbs` command: links it into ~/.local/bin, offers to keep a history of
# /customizations with git (old .bak copies get packed away into one archive), adds itself to
# backup-all (which then also saves the history before each backup), and shows orbs status.
# Safe to run again.
set -euo pipefail
C="${CUSTOMIZATIONS:-/customizations}"
HERE="$C/orbs"
STAMP="$(date +%Y-%m-%d_%H-%M-%S)"
ask() {   # ask "question" -> 0 for yes (the default; also when nobody is there to answer)
    [ -t 0 ] || return 0
    local a; read -r -p "$1 [Y/n] " a; [[ ! "$a" =~ ^[Nn] ]]
}

chmod +x "$HERE/orbs" "$HERE/backup-orbs" "$HERE/install.sh"
mkdir -p "$HOME/.local/bin"
ln -sfn "$HERE/orbs" "$HOME/.local/bin/orbs"
echo "Added the orbs command (~/.local/bin/orbs)."

# ---- history of /customizations ---------------------------------------------------
if [ -d "$C/.git" ]; then
    echo "History is already set up."
elif ! command -v git >/dev/null 2>&1; then
    if command -v pacman >/dev/null 2>&1 && ! command -v dnf >/dev/null 2>&1; then
        ask "Keeping a history needs git, which isn't installed. Install it now (sudo pacman -S git)?" \
            && sudo pacman -S --needed --noconfirm git
    elif command -v dnf >/dev/null 2>&1; then
        ask "Keeping a history needs git, which isn't installed. Install it now (sudo dnf install git)?" \
            && sudo dnf install -y git
    else
        echo "Keeping a history needs git: install it with your package manager, then run this again."
    fi
fi
if [ ! -d "$C/.git" ] && command -v git >/dev/null 2>&1 \
        && ask "Keep a history of everything in $C (a local git repository, nothing goes online)?"; then
    [ -f "$C/.gitignore" ] || cp "$HERE/gitignore" "$C/.gitignore"
    # old .bak copies: into one archive (kept in backups/, which the history skips), then away
    mapfile -d '' baks < <(find "$C" -path "$C/backups" -prune -o -path "$C/.git" -prune -o \
                                -type f \( -name '*.bak' -o -name '*.bak-*' \) -print0)
    if [ ${#baks[@]} -gt 0 ]; then
        echo "Old .bak copies in $C: ${#baks[@]} (the history replaces them)."
        if ask "Pack them into $C/backups/bak-files-$STAMP.tar.gz and remove them?"; then
            mkdir -p "$C/backups"
            printf '%s\0' "${baks[@]#/}" | tar -czf "$C/backups/bak-files-$STAMP.tar.gz" -C / --null -T -
            rm -f -- "${baks[@]}"
            echo "Packed and removed (to get one back: tar -xzf that archive -C / path/to/file)."
        fi
    fi
    # folders that are git repositories of their own keep their own history
    nested=()
    while IFS= read -r -d '' g; do
        d="$(dirname "$g")"; nested+=("${d#"$C"/}")
    done < <(find "$C" -mindepth 2 -path "$C/backups" -prune -o -name .git -print0)
    if [ ${#nested[@]} -gt 0 ]; then
        { echo "# have their own git history"; printf '/%s/\n' "${nested[@]}"; } >> "$C/.gitignore"
        echo "Left out (they have their own git history): ${nested[*]}"
    fi
    git -C "$C" init -q
    git -C "$C" config user.name >/dev/null 2>&1 || git -C "$C" config user.name "$(id -un)"
    git -C "$C" config user.email >/dev/null 2>&1 || git -C "$C" config user.email "$(id -un)@$(hostname -s 2>/dev/null || echo localhost)"
    # anything over 5 MB stays out of the history (it's still in the backups)
    big=()
    while IFS= read -r -d '' f; do
        [ "$(stat -c %s "$C/$f")" -gt 5242880 ] && big+=("$f")
    done < <(git -C "$C" ls-files --others --exclude-standard -z)
    if [ ${#big[@]} -gt 0 ]; then
        { echo "# over 5 MB"; printf '/%s\n' "${big[@]}"; } >> "$C/.gitignore"
        echo "Left out of the history (over 5 MB): ${big[*]}"
    fi
    total=$(git -C "$C" ls-files --others --exclude-standard -z | (cd "$C" && xargs -0 -r du -cb 2>/dev/null | tail -1 | cut -f1))
    echo "Recording $(git -C "$C" ls-files --others --exclude-standard | wc -l) files ($(numfmt --to=iec "${total:-0}" 2>/dev/null || echo "$total bytes"))."
    git -C "$C" add -A
    git -C "$C" commit -q -m "Starting point: the orbs, Mission Control, the split dock and the rest of $C"
    echo "History set up. orbs save / orbs changes / orbs history use it."
fi

# ---- backup-all: include the orbs command, and save the history before each backup ---
for BA in "$C/backups/backup-all" "$C/workspace-orb/backup-all"; do
    [ -f "$BA" ] && [ ! -L "$BA" ] || continue
    grep -q "orbs/backup-orbs" "$BA" && continue
    cp -p "$BA" "$C/backups/backup-all.bak-$STAMP-$(basename "$(dirname "$BA")")" 2>/dev/null || true
    python3 - "$BA" << 'PY'
import re, sys
p = sys.argv[1]
s = open(p).read()
inbox = '    "Inbox orb|$C/inbox-orb/backup-inbox-orb|inbox-orb-backup-"\n'
if inbox in s:
    s = s.replace(inbox, inbox + '    "Orbs command|$C/orbs/backup-orbs|orbs-backup-"\n', 1)
s = s.replace("# the inbox orb and the split dock.", "# the inbox orb, the orbs command and the split dock.", 1)
m = re.search(r"(?m)^  \d+\. inbox-orb-backup-\*\.tar\.gz.*\n", s)
if m:
    s = s[:m.end()] + "  0. orbs-backup-*.tar.gz            -> restore.sh\n" + s[m.end():]
    head, rest = s.split("in this order:\n", 1)
    block, tail = re.match(r"((?:  \d+\. [^\n]*\n)+)(.*)", rest, re.S).groups()
    rows = block.splitlines(True)
    rows = [re.sub(r"^  \d+\.", f"  {i}.", r) for i, r in enumerate(rows, 1)]
    s = head + "in this order:\n" + "".join(rows) + tail
hist = ('\n# Save the history of $C first (orbs save), so every backup has a matching point in it.\n'
        'if [ -d "$C/.git" ] && command -v git >/dev/null 2>&1; then\n'
        '    git -C "$C" add -A && git -C "$C" commit -q -m "Before backup-all $STAMP" 2>/dev/null \\\n'
        '        && echo "History saved." || true\nfi\n')
s = re.sub(r'(?m)^(STAMP="\$\(date[^\n]*\n)', lambda m: m.group(1) + hist, s, count=1)
open(p, "w").write(s)
PY
    bash -n "$BA" && echo "backup-all ($BA) now includes the orbs command and saves the history first."
done
[ -d "$C/.git" ] && git -C "$C" add -A && git -C "$C" commit -q -m "Added the orbs command" >/dev/null 2>&1 || true

echo
"$HERE/orbs" status || true
echo
echo "Try: orbs status · orbs doctor · orbs restart · orbs save \"what changed\" · orbs history · orbs help"
