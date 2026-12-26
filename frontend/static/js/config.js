/** 读取服务端注入的 boot 配置。 */
const node = document.getElementById('boot-data');
let boot = {};
try {
  boot = node ? JSON.parse(node.textContent) : {};
} catch (error) {
  boot = {};
}

export const BOOT = boot;
export const API_BASE = boot.api_base || '/api/v1';
export const VERSION = boot.version || '1.0.0';
