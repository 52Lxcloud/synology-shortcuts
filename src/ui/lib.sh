#!/bin/bash
# Shared by api.cgi and the package scripts.
# Shortcuts are stored in var/items/<id>/ (one file per field + icon.png). ui/config and
# ui/images/item_* are generated from them by regen.

PKG=DesktopShortcuts
PKG_TARGET=/var/packages/$PKG/target
PKG_VAR=/var/packages/$PKG/var
UI_DIR=$PKG_TARGET/ui
ITEMS=$PKG_VAR/items
APP=SYNO.SDS.DesktopShortcuts
SIZES="16 24 32 48 64 72 256"

# DSM only rebuilds its app list (/var/cache/js_config_parser) when a package starts or
# stops, so changes wait for a restart; this marker tells the page to offer one.
PENDING=$PKG_VAR/pending

# json_str <text>: print text as a JSON string literal.
json_str() {
    local s=$1
    s=${s//\\/\\\\}
    s=${s//\"/\\\"}
    s=${s//$'\t'/\\t}
    s=${s//$'\r'/}
    s=${s//$'\n'/\\n}
    printf '"%s"' "$s"
}

# field <item dir> <name>: print a stored field (empty if missing).
field() { [ -f "$1/$2" ] && cat "$1/$2"; }

# link_text <item dir>: human readable link, shown as the tooltip and in the list.
link_text() {
    if [ "$(field "$1" kind)" = url ]; then
        field "$1" url
    else
        printf '%s://local:%s%s' "$(field "$1" protocol)" "$(field "$1" port)" "$(field "$1" path)"
    fi
}

# regen: rebuild ui/config and the item icons from var/items.
regen() {
    rm -f "$UI_DIR"/images/item_*.png
    local tmp="$UI_DIR/config.tmp" first=1 dir id s icon
    {
        printf '{\n  "manager.js": {\n'
        printf '    "%s.Application": {"type": "app", "title": "快捷入口", "desc": "将 Web 应用添加到 DSM 主菜单和桌面", "icon": "images/manager_{0}.png", "appWindow": "%s.MainWindow", "allowMultiInstance": false, "allUsers": false, "depend": ["%s.MainWindow"]},\n' "$APP" "$APP" "$APP"
        printf '    "%s.MainWindow": {"type": "lib", "title": "快捷入口", "icon": "images/manager_{0}.png"}\n  },\n  ".url": {' "$APP"
        for dir in "$ITEMS"/*/; do
            dir=${dir%/}
            [ -f "$dir/title" ] || continue
            id=${dir##*/}
            for s in $SIZES; do
                icon="$dir/icon.png"
                [ -f "$icon" ] || icon="$UI_DIR/images/default_$s.png"
                cp -f "$icon" "$UI_DIR/images/item_${id}_$s.png"
            done
            [ "$first" = 1 ] || printf ','
            first=0
            printf '\n    "%s.Item%s": {"type": "url", "title": %s, "desc": %s, "icon": "images/item_%s_{0}.png", ' \
                "$APP" "$id" "$(json_str "$(field "$dir" title)")" "$(json_str "$(link_text "$dir")")" "$id"
            if [ "$(field "$dir" kind)" = url ]; then
                printf '"url": %s, ' "$(json_str "$(field "$dir" url)")"
            else
                printf '"protocol": "%s", "port": "%s", "url": %s, ' \
                    "$(field "$dir" protocol)" "$(field "$dir" port)" "$(json_str "$(field "$dir" path)")"
            fi
            # No grantPrivilege/advanceGrantPrivilege: DSM hides such entries when they are added
            # after installation (their app privileges are never registered).
            printf '"allUsers": %s}' "$(field "$dir" allusers)"
        done
        printf '\n  }\n}\n'
    } > "$tmp" && mv -f "$tmp" "$UI_DIR/config"
}
