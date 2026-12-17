// 動作確認用のタスク：子プロセスに必要な変数（PATH・HOME・プロキシの経路）があるかだけを表示する
const yn = (v) => (v ? "yes" : "no");
const env = process.env;
console.log(`hello from script_run: path=${yn(env.PATH)} home=${yn(env.HOME)} proxy=${yn(env.HTTP_PROXY || env.http_proxy)}`);
