#!/bin/bash
set -u
export PATH=/usr/bin:/bin
cd "$HOME/Circuit-Board" || exit 1
action=${1:-status}
if [[ ! -t 0 && -n ${DISPLAY:-} && ${2:-} != terminal ]]; then
    exec gnome-terminal -- /bin/bash "$0" "$action" terminal
fi
case "$action" in
    open) exec xdg-open http://127.0.0.1:7001/ ;;
    logs) exec journalctl -n 50 -f -u circuit-board -u mysql --no-pager ;;
    restart)
        read -r -p "会短暂中断教学。输入 YES 重启 Server，回车取消 " answer
        [[ $answer == YES ]] || exit 0
        sudo systemctl restart circuit-board || exit 1 ;;
    start)
        for unit in mysql circuit-board; do
            systemctl is-active --quiet "$unit" || sudo systemctl start "$unit" || exit 1
        done ;;
    status) ;;
    *) exit 2 ;;
esac
python3 check-startup.py
result=$?
echo "本机 http://127.0.0.1:7001/"
ip -o -4 addr show scope global | awk '{split($4,a,"/");print "网络地址 http://"a[1]":7001/   https://"a[1]":7443/"}'
if [[ ${2:-} == terminal ]]; then read -r -p "按回车关闭窗口，服务继续运行。" _; fi
exit "$result"
