#!/bin/bash
# Backend of the management page. DSM administrators only.
#   GET  api.cgi?action=list
#   POST api.cgi?action=save    id(optional) title kind protocol port path url allusers icon(base64 PNG, optional)
#   POST api.cgi?action=delete  id
# POST requests must carry "X-Desktop-Shortcuts: 1" (cross-site forms cannot set custom headers).

. /var/packages/DesktopShortcuts/target/ui/lib.sh

reply() {
    printf 'Status: %s\r\nContent-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n\r\n%s\n' "$1" "$2"
    exit 0
}
fail() { reply "$1" "{\"error\": $(json_str "$2")}"; }

urldecode() {
    local v=${1//+/ }
    printf '%b' "${v//%/\\x}"
}

# qs <name>: value from QUERY_STRING.
qs() {
    local p
    local IFS='&'
    for p in $QUERY_STRING; do
        [ "${p%%=*}" = "$1" ] && { urldecode "${p#*=}"; return; }
    done
}

# ---- read the body before anything else touches stdin --------------------
body=
if [ "$REQUEST_METHOD" = POST ]; then
    case "${CONTENT_LENGTH:-0}" in *[!0-9]*) fail "400 Bad Request" "请求无效" ;; esac
    [ "${CONTENT_LENGTH:-0}" -le 2097152 ] || fail "413 Payload Too Large" "请求太大"
    body=$(head -c "${CONTENT_LENGTH:-0}")
    [ "$HTTP_X_DESKTOP_SHORTCUTS" = 1 ] || fail "403 Forbidden" "请求来源无效"
fi

# ---- DSM login ------------------------------------------------------------
# authenticate.cgi prints the user of the session in HTTP_COOKIE. DSM's CSRF protection also
# needs the session's SynoToken, which the page sends in X-SYNO-TOKEN.
action=$(qs action)
user=$(REQUEST_METHOD=GET QUERY_STRING="SynoToken=$HTTP_X_SYNO_TOKEN" /usr/syno/synoman/webman/modules/authenticate.cgi 2>/dev/null | head -n1 | tr -d '\r')
[ -n "$user" ] || fail "401 Unauthorized" "未登录 DSM，请刷新页面后重试"
admins=$(grep '^administrators:' /etc/group | cut -d: -f4)
case ",$admins," in *",$user,"*) ;; *) fail "403 Forbidden" "仅管理员可以管理快捷方式" ;; esac

# ---- form fields ----------------------------------------------------------
declare -A F
if [ -n "$body" ]; then
    IFS='&' read -ra pairs <<< "$body"
    for p in "${pairs[@]}"; do
        k=${p%%=*}
        v=; [ "$k" = "$p" ] || v=${p#*=}
        F[$(urldecode "$k")]=$(urldecode "$v")
    done
fi

PATH_RE='^/[A-Za-z0-9._~!$&()*+,;=:@%/?#[-]*$'
URL_RE='^https?://[^[:space:]"\<>]+$'

valid_id() { [[ $1 =~ ^[0-9]{10,20}$ ]] && [ -d "$ITEMS/$1" ]; }

do_list() {
    local out= dir id
    for dir in "$ITEMS"/*/; do
        dir=${dir%/}
        [ -f "$dir/title" ] || continue
        id=${dir##*/}
        [ -z "$out" ] || out+=","
        out+="{\"id\": \"$id\", \"title\": $(json_str "$(field "$dir" title)"), \"kind\": \"$(field "$dir" kind)\""
        out+=", \"protocol\": \"$(field "$dir" protocol)\", \"port\": \"$(field "$dir" port)\", \"path\": $(json_str "$(field "$dir" path)")"
        out+=", \"url\": $(json_str "$(field "$dir" url)"), \"allusers\": $(field "$dir" allusers)"
        out+=", \"custom\": $([ -f "$dir/icon.png" ] && echo true || echo false)"
        out+=", \"link\": $(json_str "$(link_text "$dir")"), \"icon\": \"images/item_${id}_64.png?v=$(date -r "$UI_DIR/images/item_${id}_64.png" +%s 2>/dev/null)\"}"
    done
    reply "200 OK" "{\"items\": [$out], \"pending\": $([ -f "$PENDING" ] && echo true || echo false)}"
}

do_save() {
    local id=${F[id]} title kind protocol= port= path= url= allusers=false dir new=
    title=$(printf '%s' "${F[title]}" | tr -d '\000-\037\177')
    [ -n "$title" ] || fail "400 Bad Request" "名称不能为空"
    [ ${#title} -le 120 ] || fail "400 Bad Request" "名称太长"

    kind=${F[kind]}
    case "$kind" in
        port)
            protocol=${F[protocol]}
            [[ $protocol =~ ^https?$ ]] || fail "400 Bad Request" "协议只能是 http 或 https"
            port=${F[port]}
            [[ $port =~ ^[0-9]{1,5}$ ]] && [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || fail "400 Bad Request" "端口无效"
            path=${F[path]:-/}
            [[ $path =~ $PATH_RE ]] && [ ${#path} -le 300 ] || fail "400 Bad Request" "路径无效，需以 / 开头"
            ;;
        url)
            url=${F[url]}
            [[ $url =~ $URL_RE ]] && [ ${#url} -le 500 ] || fail "400 Bad Request" "网址无效，需以 http:// 或 https:// 开头"
            ;;
        *) fail "400 Bad Request" "链接方式无效" ;;
    esac
    [ "${F[allusers]}" = true ] && allusers=true

    if [ -n "$id" ]; then
        valid_id "$id" || fail "404 Not Found" "快捷方式不存在"
    else
        id=$(date +%s)$(printf '%05d' $((RANDOM % 100000)))
        new=1
    fi
    dir=$ITEMS/$id
    mkdir -p "$dir" || fail "500 Internal Server Error" "无法写入 $ITEMS"

    if [ -n "${F[icon]}" ]; then
        [[ ${F[icon]} =~ ^[A-Za-z0-9+/=]+$ ]] || fail "400 Bad Request" "图标数据无效"
        printf '%s' "${F[icon]}" | base64 -d 2>/dev/null > "$dir/icon.tmp"
        if [ "$(head -c 8 "$dir/icon.tmp" | od -An -tx1 | tr -d ' \n')" != 89504e470d0a1a0a ]; then
            rm -f "$dir/icon.tmp"
            [ -z "$new" ] || rm -rf "$dir"
            fail "400 Bad Request" "图标不是 PNG"
        fi
        mv -f "$dir/icon.tmp" "$dir/icon.png"
    fi

    printf '%s' "$title" > "$dir/title"
    printf '%s' "$kind" > "$dir/kind"
    printf '%s' "$protocol" > "$dir/protocol"
    printf '%s' "$port" > "$dir/port"
    printf '%s' "$path" > "$dir/path"
    printf '%s' "$url" > "$dir/url"
    printf '%s' "$allusers" > "$dir/allusers"
    regen || fail "500 Internal Server Error" "无法生成 DSM 配置"
    touch "$PENDING"
    reply "200 OK" "{\"id\": \"$id\"}"
}

do_delete() {
    local id=${F[id]}
    valid_id "$id" || fail "404 Not Found" "快捷方式不存在"
    rm -rf "${ITEMS:?}/$id"
    regen || fail "500 Internal Server Error" "无法生成 DSM 配置"
    touch "$PENDING"
    reply "200 OK" "{}"
}

case "$REQUEST_METHOD:$action" in
    GET:list) do_list ;;
    POST:save) do_save ;;
    POST:delete) do_delete ;;
    *) fail "400 Bad Request" "未知操作" ;;
esac
