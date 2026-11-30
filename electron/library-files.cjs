const fs = require('node:fs');
const path = require('node:path');

async function openLibraryFile(root, relativePath, openPath) {
  if (typeof relativePath !== 'string' || !relativePath || path.isAbsolute(relativePath)) {
    throw new Error('请从资料库选择要打开的文件。');
  }
  let directory, target;
  try {
    directory = fs.realpathSync(root);
    target = fs.realpathSync(path.resolve(directory, relativePath));
    if (!fs.statSync(target).isFile()) throw new Error('not a file');
  } catch {
    throw new Error('资料文件已移动或无法读取，请刷新列表后重试。');
  }
  const relative = path.relative(directory, target);
  if (relative === '..' || relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative)) {
    throw new Error('只能打开当前资料目录中的文件。');
  }
  const error = await openPath(target);
  if (error) throw new Error('无法用默认程序打开此文件，请检查文件关联，或使用“查看位置”。');
}

module.exports = { openLibraryFile };
