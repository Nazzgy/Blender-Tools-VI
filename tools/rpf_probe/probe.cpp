// Optional ViceHook test plugin. Host reads never constitute a game mount.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>

static void (*waitFrame)(DWORD);

static void run() {
    wchar_t path[32768];
    const auto length = GetEnvironmentVariableW(L"BTVI_PROBE_ARCHIVE", path, 32768);
    if (!length || length >= 32768) return;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                              FILE_ATTRIBUTE_NORMAL, nullptr);
    LARGE_INTEGER size{};
    unsigned char head[64]{};
    DWORD read = 0, table = 0, entries = 0;
    bool ok = false;
    if (file != INVALID_HANDLE_VALUE) {
        if (GetFileSizeEx(file, &size) && ReadFile(file, head, sizeof head, &read, nullptr)
                && read == sizeof head && !memcmp(head, "9FPR", 4)) {
            memcpy(&table, head + 8, 4);
            memcpy(&entries, head + 36, 4);
            ok = table >= 64 && table <= size.QuadPart && entries > 0;
        }
        CloseHandle(file);
    }
    wchar_t log[32768];
    const auto n = GetEnvironmentVariableW(L"BTVI_PROBE_LOG", log, 32768);
    if (n && n < 32768) {
        HANDLE output = CreateFileW(log, GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_NEW,
                                   FILE_ATTRIBUTE_NORMAL, nullptr);
        if (output != INVALID_HANDLE_VALUE) {
            char line[256];
            int len = sprintf_s(line, "ASI header_ok=%d bytes=%lld toc_end=%lu entries=%lu game_mount=unknown\n",
                                int(ok), size.QuadPart, table, entries);
            DWORD written;
            if (len > 0) WriteFile(output, line, len, &written, nullptr);
            CloseHandle(output);
        }
    }
    for (;;) waitFrame(1000);
}

BOOL WINAPI DllMain(HINSTANCE self, DWORD reason, LPVOID reserved) {
    if (reason != DLL_PROCESS_ATTACH && reason != DLL_PROCESS_DETACH) return TRUE;
    auto api = GetModuleHandleW(L"ViceHook.dll");
    if (!api) return reason != DLL_PROCESS_ATTACH;
    if (reason == DLL_PROCESS_ATTACH) {
        auto reg = reinterpret_cast<void (*)(HMODULE, void (*)())>(GetProcAddress(api, "scriptRegister"));
        waitFrame = reinterpret_cast<void (*)(DWORD)>(GetProcAddress(api, "scriptWait"));
        if (!reg || !waitFrame) return FALSE;
        reg(self, run);
    } else if (!reserved) {
        auto unreg = reinterpret_cast<void (*)(HMODULE)>(GetProcAddress(api, "scriptUnregister"));
        if (unreg) unreg(self);
    }
    return TRUE;
}
