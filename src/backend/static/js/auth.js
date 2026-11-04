/**
 * 登录认证逻辑 — 账号+密码，昵称为展示名
 */
const Auth = {
    _tokenKey: 'zhi聘_auth_token',

    _saveToken(tokens) {
        if (tokens && tokens.access) {
            localStorage.setItem(this._tokenKey, tokens.access);
        }
    },

    _getToken() {
        return localStorage.getItem(this._tokenKey);
    },

    _clearToken() {
        localStorage.removeItem(this._tokenKey);
    },

    async check() {
        try {
            const data = await api.get('/user/info');
            return data || null;
        } catch {
            return null;
        }
    },

    async login(account, password) {
        const result = await api.post('/login', { account, password });
        if (result && result.tokens) {
            this._saveToken(result.tokens);
        }
        return result;
    },

    async register(account, password, username, email) {
        const body = { account, password };
        if (username) body.username = username;
        if (email) body.email = email;
        const result = await api.post('/register', body);
        if (result && result.tokens) {
            this._saveToken(result.tokens);
        }
        return result;
    },

    async logout() {
        try {
            await api.post('/logout');
        } catch (e) {
            console.error('Logout API failed:', e.message);
        } finally {
            this._clearToken();
            window.location.href = '/login/';
        }
    }
};
