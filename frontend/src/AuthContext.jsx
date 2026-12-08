import {createContext, useCallback, useContext, useEffect, useState} from 'react';
import {authApi} from './api/index.js';
import {clearTokens, hasToken, saveTokens} from './api/http.js';

const AuthContext = createContext(null);

export function AuthProvider({children}) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(hasToken());

  useEffect(() => {
    if (!hasToken()) return;
    authApi.me()
      .then(setUser)
      .catch(() => clearTokens())
      .finally(() => setLoading(false));
  }, []);

  const logout = useCallback(() => {
    clearTokens();
    setUser(null);
    if (window.google && window.google.accounts) window.google.accounts.id.disableAutoSelect();
  }, []);

  useEffect(() => {
    window.addEventListener('aitutor:logout', logout);
    return () => window.removeEventListener('aitutor:logout', logout);
  }, [logout]);

  async function loginWithGoogle(idToken) {
    const data = await authApi.google(idToken);
    saveTokens(data.access, data.refresh);
    setUser(data.user);
  }

  return (
    <AuthContext.Provider value={{user, loading, loginWithGoogle, logout}}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
