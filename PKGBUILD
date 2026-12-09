# Maintainer: Fábio Luciano <fabio@naoimporta.com>
# Source-tarball recipe for Arch Linux and the AUR (`tessera-tiling`).
# Built from the release source tarball by makepkg; the installed binary is `tessera`.
# `scripts/sync-aur.py` updates `pkgver`, `pkgrel`, and `sha256sums` on new releases.
# shellcheck disable=SC2034,SC2154
pkgbase=tessera-tiling
pkgname=(tessera-tiling tessera-tiling-ui-gtk tessera-tiling-ui-qt)
pkgver=0.1.0
pkgrel=1
pkgdesc='Tiling application that arranges windows through the system window manager'
arch=('x86_64' 'aarch64')
url='https://tesseratiling.app'
license=('LicenseRef-Tessera-EULA')
depends=('gcc-libs' 'glibc' 'libdbus')
makedepends=('rust>=1.100' 'cargo' 'pkgconf' 'dbus' 'qt6-base' 'qt6-declarative' 'qt6-svg' 'ki18n' 'cmake')
makedepends+=('gtk4>=4.18' 'kirigami' 'kirigami-addons')
optdepends=('systemd: optional user service (tessera.service)')
options=('!lto' '!debug')
source=("tessera-$pkgver.tar.gz::https://github.com/tessera-tiling/tessera-tiling/releases/download/v$pkgver/tessera-$pkgver-source.tar.gz")
sha256sums=('SKIP')

prepare() {
    cd "tessera-$pkgver" || return
    cargo fetch --locked --target "$(rustc -vV | sed -n 's/host: //p')"
}

build() {
    cd "tessera-$pkgver" || return
    export CARGO_TARGET_DIR=target
    cargo build --release --frozen -p tessera-worker
    cargo build --release --frozen -p tessera-app --no-default-features \
        --features ui-plugins
    cargo build --release --frozen -p tessera-ui-plugin-gtk -p tessera-ui-qt
}

check() {
    cd "tessera-$pkgver" || return
    export CARGO_TARGET_DIR=target
    cargo test --frozen --workspace --lib --bins
}

_package_base() {
    cd "tessera-$pkgver" || return
    install -Dm755 target/release/tessera "$pkgdir/usr/bin/tessera"
    install -Dm755 target/release/tessera-layout-worker "$pkgdir/usr/bin/tessera-layout-worker"

    install -Dm644 crates/tessera-app/data/app.tesseratiling.Tessera.desktop \
        "$pkgdir/usr/share/applications/app.tesseratiling.Tessera.desktop"
    install -Dm644 crates/tessera-app/data/app.tesseratiling.Tessera.metainfo.xml \
        "$pkgdir/usr/share/metainfo/app.tesseratiling.Tessera.metainfo.xml"
    install -Dm644 crates/tessera-ui/assets/icons/app.tesseratiling.Tessera.svg \
        "$pkgdir/usr/share/icons/hicolor/scalable/apps/app.tesseratiling.Tessera.svg"
    install -Dm644 crates/tessera-ui/assets/icons/tessera-window.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/tessera-window.svg"
    for icon in crates/tessera-ui/assets/icons/app.tesseratiling.Tessera-*-symbolic.svg \
        crates/tessera-ui/assets/icons/tessera-app-*-symbolic.svg; do
        install -Dm644 "$icon" "$pkgdir/usr/share/icons/hicolor/scalable/apps/${icon##*/}"
    done
    for icon in tessera-tray tessera-tray-disabled; do
        install -Dm644 "crates/tessera-ui/assets/icons/$icon.svg" "$pkgdir/usr/share/icons/hicolor/scalable/status/$icon.svg"
    done

    install -Dm644 crates/tessera-app/data/tessera.service "$pkgdir/usr/lib/systemd/user/tessera.service"

    install -Dm644 crates/tessera-app/data/tessera.1 "$pkgdir/usr/share/man/man1/tessera.1"
    install -Dm644 crates/tessera-app/data/completions/tessera.bash \
        "$pkgdir/usr/share/bash-completion/completions/tessera"
    install -Dm644 crates/tessera-app/data/completions/_tessera \
        "$pkgdir/usr/share/zsh/site-functions/_tessera"
    install -Dm644 crates/tessera-app/data/completions/tessera.fish \
        "$pkgdir/usr/share/fish/vendor_completions.d/tessera.fish"

    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -Dm644 THIRD_PARTY_LICENSES.txt "$pkgdir/usr/share/licenses/$pkgname/THIRD_PARTY_LICENSES.txt"
}

package_tessera-tiling() {
    depends=('gcc-libs' 'glibc' 'libdbus')
    replaces=('tessera')
    conflicts=('tessera')
    optdepends=('systemd: optional user service (tessera.service)'
                'xfwm4: window manager of the Xfce on X11 profile'
                'tessera-tiling-ui-gtk: GTK 4 UI provider'
                'tessera-tiling-ui-qt: Qt 6 / Kirigami UI provider')
    _package_base
}

package_tessera-tiling-ui-gtk() {
    pkgdesc='GTK 4 UI provider plugin for Tessera'
    depends=("tessera-tiling=$pkgver" 'gtk4>=4.18')
    optdepends=('libadwaita>=1.5: Adwaita look on GNOME')
    provides=("tessera-ui=$pkgver")
    replaces=("tessera-ui-gtk")
    conflicts=("tessera-ui-gtk")
    cd "tessera-$pkgver" || return
    install -Dm755 target/release/libtessera_ui_plugin_gtk.so \
        "$pkgdir/usr/lib/tessera/libtessera_ui_plugin_gtk.so"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -Dm644 THIRD_PARTY_LICENSES.txt "$pkgdir/usr/share/licenses/$pkgname/THIRD_PARTY_LICENSES.txt"
}

package_tessera-tiling-ui-qt() {
    pkgdesc='Qt 6 / Kirigami UI provider plugin for Tessera'
    depends=("tessera-tiling=$pkgver" 'qt6-base' 'qt6-declarative' 'ki18n' 'kirigami' 'kirigami-addons'
             'kdeclarative')
    optdepends=('layer-shell-qt: layer-shell HUD overlay on Wayland')
    provides=("tessera-ui=$pkgver")
    replaces=("tessera-ui-qt")
    conflicts=("tessera-ui-qt")
    cd "tessera-$pkgver" || return
    install -Dm755 target/release/libtessera_ui_plugin_qt.so \
        "$pkgdir/usr/lib/tessera/libtessera_ui_plugin_qt.so"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -Dm644 THIRD_PARTY_LICENSES.txt "$pkgdir/usr/share/licenses/$pkgname/THIRD_PARTY_LICENSES.txt"
}
