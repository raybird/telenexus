const STORAGE_TOKEN_KEY = 'telenexus_web_token';
const STORAGE_THEME_KEY = 'telenexus_theme';

export function createState(config = {}) {
  let token = window.localStorage.getItem(STORAGE_TOKEN_KEY) || '';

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
      const saved = window.localStorage.getItem(STORAGE_THEME_KEY);
      return saved === 'light' || saved === 'dark' ? saved : 'system';
    },
    setTheme(theme) {
      if (theme === 'light' || theme === 'dark') {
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
