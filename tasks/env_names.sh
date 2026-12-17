# 診断用のタスク：python_run の env_names.py と同じ内容を、シェルから起動した子で表示する（値は表示しない）
exec python3 -I "$(dirname "$0")/env_names.py"
