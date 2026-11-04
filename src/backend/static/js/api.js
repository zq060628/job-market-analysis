/**
 * API 请求封装 — JWT Token + Session Cookie
 */
var API_BASE = window.location.origin + '/api';

function _authHeaders() {
    var headers = { 'Content-Type': 'application/json' };
    var token = localStorage.getItem('zhi聘_auth_token');
    if (token) {
        headers['Authorization'] = 'Bearer ' + token;
    }
    return headers;
}

const api = {
    async get(endpoint, params = {}) {
        const url = new URL(`${API_BASE}${endpoint}`);
        Object.keys(params).forEach(k => url.searchParams.append(k, params[k]));
        const resp = await fetch(url, {
            credentials: 'include',
            headers: _authHeaders()
        });
        const data = await resp.json();
        if (data.code !== 200) {
            var errMsg = data.msg || data.detail || '请求失败(' + resp.status + ')';
            throw new Error(errMsg);
        }
        return data.data;
    },
    async getRaw(endpoint, params = {}) {
        const url = new URL(`${API_BASE}${endpoint}`);
        Object.keys(params).forEach(k => url.searchParams.append(k, params[k]));
        const resp = await fetch(url, {
            credentials: 'include',
            headers: _authHeaders()
        });
        return await resp.json();
    },
    async post(endpoint, body = {}) {
        const resp = await fetch(`${API_BASE}${endpoint}`, {
            method: 'POST',
            headers: _authHeaders(),
            credentials: 'include',
            body: JSON.stringify(body)
        });
        const data = await resp.json();
        if (data.code !== 200) {
            var errMsg = data.msg || data.detail || '请求失败(' + resp.status + ')';
            throw new Error(errMsg);
        }
        return data.data;
    },
    async postRaw(endpoint, body = {}) {
        const resp = await fetch(`${API_BASE}${endpoint}`, {
            method: 'POST',
            headers: _authHeaders(),
            credentials: 'include',
            body: JSON.stringify(body)
        });
        return await resp.json();
    }
};
