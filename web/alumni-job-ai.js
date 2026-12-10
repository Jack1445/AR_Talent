const $ = id => document.getElementById(id);
function status(text, error = false) { $("status").textContent = text; $("status").classList.toggle("error", error); }
function fill(config) {
  $("baseUrl").value = config.base_url || "";
  $("model").value = config.model || "";
  $("prompt").value = config.prompt || "";
  $("apiKey").value = "";
  $("keyState").textContent = config.has_key ? "已保存" : "未配置";
  $("saveConfig").disabled = Boolean(config.managed);
  if (config.managed) status("服务器设置由部署环境变量管理；此页可测试连接。 ");
}
async function post(path, body = null) {
  const response = await fetch(path, { method: "POST", headers: { "X-AR-Config": "1", ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
  return result;
}
document.addEventListener("DOMContentLoaded", async () => {
  let managed = false;
  $("configForm").addEventListener("submit", async event => {
    event.preventDefault();
    const button = $("saveConfig");
    button.disabled = true;
    status("正在保存…");
    try {
      const config = await post("api/alumni-job-ai-config", { base_url: $("baseUrl").value.trim(), model: $("model").value.trim(), api_key: $("apiKey").value, prompt: $("prompt").value });
      managed = Boolean(config.managed);
      fill(config);
      status("校友 JD 解析设置已保存。");
    } catch (error) { status(error.message, true); }
    finally { button.disabled = managed; }
  });
  $("toggleKey").addEventListener("click", () => {
    $("apiKey").type = $("apiKey").type === "password" ? "text" : "password";
    $("toggleKey").textContent = $("apiKey").type === "password" ? "显示" : "隐藏";
  });
  $("testConnection").addEventListener("click", async () => {
    const button = $("testConnection");
    button.disabled = true;
    $("testResult").hidden = true;
    status("正在测试解析…");
    try {
      const result = await post("api/alumni-job-ai-test");
      $("testResult").hidden = false;
      $("testMeta").textContent = result.model;
      $("testReply").textContent = JSON.stringify(result.fields, null, 2);
      status(Object.keys(result.fields).length ? "测试通过，字段已解析。" : "连接成功，但示例字段未被提取，请调整提示词。", !Object.keys(result.fields).length);
    } catch (error) { status(`测试失败：${error.message}`, true); }
    finally { button.disabled = false; }
  });
  try {
    const response = await fetch("api/alumni-job-ai-config", { cache: "no-store" });
    const config = await response.json();
    if (!response.ok) throw new Error(config.error || `HTTP ${response.status}`);
    managed = Boolean(config.managed);
    fill(config);
  } catch (error) { status(error.message, true); }
});
