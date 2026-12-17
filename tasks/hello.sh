# 動作確認用のタスク：子プロセスに必要な変数（PATH・HOME・プロキシの経路）があるかだけを表示する
yn() { if [ -n "$1" ]; then echo yes; else echo no; fi; }
echo "hello from shell_run: path=$(yn "$PATH") home=$(yn "$HOME") proxy=$(yn "${HTTP_PROXY:-$http_proxy}")"
