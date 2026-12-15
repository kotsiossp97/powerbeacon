type AgentOsOptions = "linux" | "windows";

const KEY_PLACEHOLDER = "<enrollment-key>";

const getBackendUrl = () => {
  return import.meta.env.VITE_API_BASE_URL || window.location.origin;
};

const getInstallCommand = (
  platform: AgentOsOptions,
  enrollmentKey?: string,
) => {
  const backendUrl = getBackendUrl();
  const key = enrollmentKey || KEY_PLACEHOLDER;
  if (platform === "linux") {
    return `curl -fsSL ${backendUrl}/install-agent.sh | sudo bash -s -- --backend ${backendUrl} --enrollment-key '${key}'`;
  } else {
    return `powershell -ExecutionPolicy Bypass -Command "& { $(irm ${backendUrl}/install-agent.ps1) } -BackendURL '${backendUrl}' -EnrollmentKey '${key}'"`;
  }
};

const getManualInstructions = (
  platform: AgentOsOptions,
  enrollmentKey?: string,
) => {
  const backendUrl = getBackendUrl();
  const key = enrollmentKey || KEY_PLACEHOLDER;
  if (platform === "linux") {
    return [
      "# Download the agent binary:",
      `wget ${backendUrl}/agents/linux-amd64 -O powerbeacon-agent`,
      "",
      "# Make it executable:",
      "chmod +x powerbeacon-agent",
      "",
      "# Run the agent:",
      `AGENT_ENROLLMENT_KEY='${key}' ./powerbeacon-agent -backend ${backendUrl}`,
    ];
  } else {
    return [
      "# Download the agent binary:",
      `Invoke-WebRequest -Uri ${backendUrl}/agents/windows-amd64.exe -OutFile powerbeacon-agent.exe`,
      "",
      "# Run the agent:",
      `$env:AGENT_ENROLLMENT_KEY = '${key}'`,
      `.\\powerbeacon-agent.exe -backend ${backendUrl}`,
    ];
  }
};

export { getInstallCommand, getManualInstructions };
