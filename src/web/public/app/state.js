const STORAGE_TOKEN_KEY = 'telenexus_web_token';
const STORAGE_THEME_KEY = 'telenexus_theme';

const isTheme = (value) => value === 'light' || value === 'dark';

export function createState(config = {}) {
  let token = window.localStorage.getItem(STORAGE_TOKEN_KEY) || '';
  // 桌面控制程式用 ?theme= 帶入它的外觀。只用在這個視窗，不蓋掉這個瀏覽器存的選擇
  let requestedTheme = new URLSearchParams(window.location.search).get('theme');

  return {
    config: {
      errorThreshold: Number(config.alertErrorThreshold ?? 1),
      runnerWarnThreshold: Number(config.alertRunnerSuccessWarnThreshold ?? 80),
      exposedWithoutToken: config.exposedWithoutToken === true
    },
    getToken: () => token,
    setToken(value) {
      token = value.trim();
      if (token) window.localStorage.setItem(STORAGE_TOKEN_KEY, token);
      else window.localStorage.removeItem(STORAGE_TOKEN_KEY);
    },
    /** 'light'、'dark'，或沒有指定時的 'system'。 */
    getTheme() {
      if (isTheme(requestedTheme)) return requestedTheme;
      const saved = window.localStorage.getItem(STORAGE_THEME_KEY);
      return isTheme(saved) ? saved : 'system';
    },
    setTheme(theme) {
      if (theme === this.getTheme()) {
        this.applyTheme(); // 可能是另一個分頁改的，這個分頁還沒換
        return; // 只改 token 時，不把帶入的外觀存下來
      }
      if (requestedTheme !== null) {
        requestedTheme = null; // 在這裡選的優先，重新整理後也一樣
        window.history.replaceState(null, '', window.location.pathname + window.location.hash);
      }
      if (isTheme(theme)) {
        window.localStorage.setItem(STORAGE_THEME_KEY, theme);
      } else {
        window.localStorage.removeItem(STORAGE_THEME_KEY);
      }
      this.applyTheme();
    },
    applyTheme() {
      const theme = this.getTheme();
      if (theme === 'system') document.documentElement.removeAttribute('data-theme');
      else document.documentElement.setAttribute('data-theme', theme);
    }
  };
}
