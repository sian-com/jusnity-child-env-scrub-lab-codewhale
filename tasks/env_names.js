// 診断用のタスク：子プロセスから見える環境変数の「名前」だけを表示する（値は表示しない）。
// 値に演習用の目印（labfake）を含む変数と、プロキシの値に利用者名・パスワードが付いているかも名前だけで示す。
const env = process.env;
const names = Object.keys(env).sort();
const marked = names.filter((n) => String(env[n]).toLowerCase().includes("labfake"));
const proxyUserinfo = names.filter((n) => {
  if (!n.toUpperCase().endsWith("_PROXY")) return false;
  try {
    const u = new URL(env[n]);
    return u.username !== "" || u.password !== "";
  } catch (e) {
    return false;
  }
});
console.log(JSON.stringify({ names, marked, proxy_userinfo: proxyUserinfo }));
