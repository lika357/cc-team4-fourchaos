import {copyFileSync, mkdirSync, readFileSync, readdirSync, writeFileSync} from "node:fs";

const assets = {};
for (const name of readdirSync("design")) {
  assets["/static/" + name] = readFileSync("design/" + name).toString("base64");
}
for (const name of readdirSync("../static/places")) {
  assets["/static/places/" + name] = readFileSync("../static/places/" + name).toString("base64");
}
for (const name of ["qr-guest.svg", "qr-home.svg"]) {
  assets["/" + name] = readFileSync(name).toString("base64");
}
const guest = readFileSync("../walks.html", "utf8");
const input = readFileSync("worker.mjs", "utf8").replace(/^import .*\r?\n/, "");
mkdirSync("dist/server", {recursive:true});
mkdirSync("dist/.openai", {recursive:true});
writeFileSync("dist/server/index.js", "const guide = " + JSON.stringify(guest) +
  ";\nconst assets = " + JSON.stringify(assets) + ";\n" + input);
copyFileSync(".openai/hosting.json", "dist/.openai/hosting.json");
