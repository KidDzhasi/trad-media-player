#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_DIR="${HOME}/.local/share/applications"
ICON_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"
BIN_DIR="${HOME}/.local/bin"

mkdir -p "${DESKTOP_DIR}" "${ICON_DIR}" "${BIN_DIR}"
cp "${APP_DIR}/assets/trad-media-player.svg" "${ICON_DIR}/trad-media-player.svg"
chmod +x "${APP_DIR}/trad-media-player"
ln -sf "${APP_DIR}/trad-media-player" "${BIN_DIR}/trad-media-player"

cat > "${DESKTOP_DIR}/trad-media-player.desktop" <<EOF
[Desktop Entry]
Name=Trad Media Player
GenericName=Music & Video Player
Comment=Linux Media Player with Stellio 12/20-Band EQ, 14 Sound Effects & Chameleon Themes
Exec=${APP_DIR}/trad-media-player %F
Icon=trad-media-player
Terminal=false
Type=Application
Categories=AudioVideo;Audio;Video;Player;GTK;
MimeType=audio/mpeg;audio/flac;audio/ogg;audio/opus;audio/mp4;audio/wav;audio/aac;video/mp4;video/x-matroska;video/webm;video/x-msvideo;video/quicktime;
StartupWMClass=io.trad.MediaPlayer
EOF

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "${DESKTOP_DIR}" || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" >/dev/null 2>&1 || true

echo "Installed Trad Media Player desktop launcher to ${DESKTOP_DIR}/trad-media-player.desktop"
echo "Installed CLI symlink to ${BIN_DIR}/trad-media-player"
