import fs from "node:fs";
import path from "node:path";

const appDir = path.resolve(import.meta.dirname, "..");
const projectRoot = path.resolve(appDir, "..");
const tauriDir = path.join(appDir, "src-tauri");
const binariesDir = path.join(tauriDir, "binaries");

const sourceSkillsDir = path.join(
  projectRoot,
  ".fast-agent",
  "skills"
);

const bundledSkillsDir = path.join(
  binariesDir,
  ".fast-agent",
  "skills"
);


if (!fs.existsSync(sourceSkillsDir)) {
  console.error(`Local Skill source directory does not exist: ${sourceSkillsDir}`);
  process.exit(1);
}

fs.cpSync(sourceSkillsDir, bundledSkillsDir, {
  recursive: true,
  force: true,
});

console.log(
  `Copied local Skills: ${path.relative(appDir, sourceSkillsDir)} -> ` +
  `${path.relative(appDir, bundledSkillsDir)}`
);

const requiredPaths = [
  path.join(binariesDir, "codesys-assistant-x86_64-pc-windows-msvc.exe"),
  path.join(binariesDir, "_internal"),
  path.join(binariesDir, ".fast-agent"),
  path.join(binariesDir, ".fast-agent", "fast-agent.yaml"),
  path.join(binariesDir, ".fast-agent", "fast-agent.secrets.yaml"),
  path.join(binariesDir, ".fast-agent", "skills"),
  path.join(binariesDir, ".fast-agent", "skills", "codesys-helper"),
  path.join(
    binariesDir,
    ".fast-agent",
    "skills",
    "codesys-helper",
    "SKILL.md"
  ),
  path.join(binariesDir, "mcptoolkit-for-codesys"),
  path.join(
    binariesDir,
    "mcptoolkit-for-codesys",
    "mcptoolkit-for-codesys.exe"
  ),
  path.join(binariesDir, "mcptoolkit-for-codesys", "_internal")
];


const missing = requiredPaths.filter((entry) => !fs.existsSync(entry));

if (missing.length > 0) {
  console.error("Backend bundle is incomplete. Missing required files/directories:");
  for (const entry of missing) {
    console.error(`- ${path.relative(appDir, entry)}`);
  }

  console.error("");
  console.error("Please prepare the Python backend bundle under:");
  console.error(path.relative(appDir, binariesDir));

  process.exit(1);
}

console.log("Backend bundle is ready:");
console.log(`- ${path.relative(appDir, path.join(binariesDir, "codesys-assistant-x86_64-pc-windows-msvc.exe"))}`);
console.log(`- ${path.relative(appDir, path.join(binariesDir, "_internal"))}`);
console.log(`- ${path.relative(appDir, path.join(binariesDir, ".fast-agent"))}`);
console.log(`- ${path.relative(appDir, path.join(binariesDir, "mcptoolkit-for-codesys"))}`);
