import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { Permission, Role, UserResponse } from "@/api/access";
import { accessApi } from "@/api/access";
import { derivePermissions } from "./permissions";

// 过渡鉴权方案（后端暂无登录态/会话/Token/GET /users）：
// 以「当前用户上下文」承载操作者身份，持久化到 localStorage。
// 所有带 user_id 的治理调用从此处注入 currentUser.id。真实 SSO 待后端补齐。

const STORAGE_KEY = "manju.admin.currentUser";

interface CurrentUserContextValue {
  currentUser: UserResponse | null;
  permissions: Permission[];
  hasPermission: (perm: Permission) => boolean;
  setCurrentUser: (user: UserResponse | null) => void;
  createAndSetUser: (name: string, roles: Role[]) => Promise<UserResponse>;
}

const CurrentUserContext = createContext<CurrentUserContextValue | null>(null);

function loadStored(): UserResponse | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as UserResponse) : null;
  } catch {
    return null;
  }
}

export function CurrentUserProvider({ children }: { children: ReactNode }) {
  const [currentUser, setCurrentUserState] = useState<UserResponse | null>(
    () => loadStored(),
  );

  useEffect(() => {
    if (currentUser) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(currentUser));
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
  }, [currentUser]);

  const setCurrentUser = useCallback((user: UserResponse | null) => {
    setCurrentUserState(user);
  }, []);

  const createAndSetUser = useCallback(
    async (name: string, roles: Role[]) => {
      const user = await accessApi.createUser({ name, roles });
      setCurrentUserState(user);
      return user;
    },
    [],
  );

  const permissions = useMemo<Permission[]>(() => {
    if (!currentUser) return [];
    // 优先用后端返回的 permissions；缺失则从角色推导。
    return currentUser.permissions?.length
      ? currentUser.permissions
      : derivePermissions(currentUser.roles ?? []);
  }, [currentUser]);

  const hasPermission = useCallback(
    (perm: Permission) => permissions.includes(perm),
    [permissions],
  );

  const value = useMemo<CurrentUserContextValue>(
    () => ({
      currentUser,
      permissions,
      hasPermission,
      setCurrentUser,
      createAndSetUser,
    }),
    [currentUser, permissions, hasPermission, setCurrentUser, createAndSetUser],
  );

  return (
    <CurrentUserContext.Provider value={value}>
      {children}
    </CurrentUserContext.Provider>
  );
}

export function useCurrentUser(): CurrentUserContextValue {
  const ctx = useContext(CurrentUserContext);
  if (!ctx) {
    throw new Error("useCurrentUser must be used within CurrentUserProvider");
  }
  return ctx;
}
