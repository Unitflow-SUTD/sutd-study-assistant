const fs = require('node:fs');
const path = require('node:path');

function backendPython(python, env) {
  const directory = path.dirname(python);
  if (process.platform === 'win32' && path.basename(python).toLowerCase() === 'python.exe' &&
      path.basename(directory).toLowerCase() === 'scripts') {
    const config = path.join(directory, '..', 'pyvenv.cfg');
    if (fs.existsSync(config)) {
      const home = /^home[ \t]*=[ \t]*(.+)$/im.exec(fs.readFileSync(config, 'utf8'))?.[1].trim();
      if (home && path.isAbsolute(home)) {
        const executable = path.join(home, 'python.exe');
        // Match CPython's venv redirector while keeping Electron the real interpreter's parent.
        if (fs.existsSync(executable)) return { executable, env: { ...env, __PYVENV_LAUNCHER__: path.resolve(python) } };
      }
    }
  }
  return { executable: python, env };
}

module.exports = { backendPython };
