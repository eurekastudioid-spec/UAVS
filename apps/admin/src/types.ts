export interface AdminUser {
  id: string;
  email: string;
  displayName: string;
  isActive: boolean;
  isSuperadmin: boolean;
  createdAt: string;
  organizations: Array<{ id: string; name: string; role: string }>;
}

export interface AdminOrganization {
  id: string;
  name: string;
  slug: string;
  plan: string;
  createdAt: string;
  userCount: number;
  projectCount: number;
  deviceCount: number;
  licensePlan: string | null;
  licenseStatus: string | null;
}

export interface AdminLicense {
  id: string;
  organizationId: string;
  organizationName: string;
  plan: string;
  status: string;
  expiresAt: string | null;
  trialEndsAt: string | null;
  maxDevices: number;
  offlineGraceHours: number;
  features: Record<string, unknown>;
  createdAt: string;
}

export interface AdminLicenseCreateResult {
  license: AdminLicense;
  licenseKey: string;
}

export interface AdminDevice {
  id: string;
  organizationId: string;
  organizationName: string;
  name: string;
  platform: string;
  appVersion: string | null;
  status: string;
  lastSeenAt: string | null;
  createdAt: string;
}

export interface AdminAuditLog {
  id: string;
  organizationId: string | null;
  userId: string | null;
  action: string;
  entityType: string | null;
  entityId: string | null;
  details: Record<string, unknown>;
  createdAt: string;
}

export interface AdminOverview {
  users: number;
  organizations: number;
  devices: number;
  activeLicenses: number;
  projects: number;
  renders: number;
}

export interface LoginResult {
  token: string;
  user: { id: string; email: string; displayName: string; isSuperadmin: boolean };
}
