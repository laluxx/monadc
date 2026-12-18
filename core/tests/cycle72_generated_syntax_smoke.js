const assert = require("node:assert/strict");
const path = require("node:path");

const outputDirectory = process.argv[2];
assert.ok(outputDirectory, "pass the Agda JavaScript output directory");
const syntax = require(path.join(
  outputDirectory,
  "jAgda.Cycle72.GeneratedSyntax.js",
));
const accepts = syntax["compiled-constructor?"];

assert.equal(accepts(syntax["example-family"])(17n), true);
assert.equal(accepts(syntax["example-family"])(18n), false);
console.log("generated syntax accepted its declared constructor and rejected an unknown one");
