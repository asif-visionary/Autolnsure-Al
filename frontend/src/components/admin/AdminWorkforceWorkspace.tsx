import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  RefreshCw,
  Search,
  Shield,
  Users,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiRequest } from "@/lib/api";

interface AdminStaffDirectoryItem {
  staff_id: string;
  employee_code: string;
  full_name: string;
  work_email: string;
  role: string;
  role_display_name: string;
  department_id: string | null;
  department_name: string | null;
  designation_title: string | null;
  insurance_scope: string;
  employment_status: string;
  account_status: string;
  availability_status: string;
  is_available: boolean;
  maximum_active_assignments: number | null;
  active_claims: number;
  open_exceptions: number;
  pending_tasks: number;
  workload_percentage: number | null;
  joined_at: string;
  last_login_at: string | null;
}

interface AdminStaffDirectoryResponse {
  total: number;
  page: number;
  page_size: number;
  items: AdminStaffDirectoryItem[];
}

interface AdminStaffDetailResponse {
  staff: AdminStaffDirectoryItem;
  permissions: string[];
  history: {
    id: string;
    actor_role: string;
    action: string;
    details_json: Record<string, unknown>;
    created_at: string;
  }[];
}

interface AdminWorkloadOverviewResponse {
  generated_at: string;
  total_staff: number;
  active_staff: number;
  available_staff: number;
  assigned_claims: number;
  open_exceptions: number;
  pending_tasks: number;
  unassigned_claims: number;
  unassigned_exceptions: number;
}

interface DepartmentWorkloadItem {
  department_id: string;
  code: string;
  name: string;
  is_active: boolean;
  staff_count: number;
  active_claims: number;
  open_exceptions: number;
}

interface UnassignedWorkItem {
  work_type: string;
  id: string;
  reference: string;
  insurance_type: string;
  status_or_severity: string;
  created_at: string;
}

export function AdminWorkforceWorkspace({
  globalSearch = "",
  defaultTab = "directory",
}: {
  globalSearch?: string;
  defaultTab?: string;
}) {
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState(defaultTab);
  const [search, setSearch] = useState(globalSearch);
  const [roleFilter, setRoleFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedStaffId, setSelectedStaffId] = useState<string | null>(null);

  const [editName, setEditName] = useState("");
  const [editRole, setEditRole] = useState("");
  const [roleReason, setRoleReason] = useState("");
  const [availStatus, setAvailStatus] = useState("available");
  const [capValue, setCapValue] = useState("10");
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  useEffect(() => {
    setActiveTab(defaultTab);
  }, [defaultTab]);

  useEffect(() => {
    setSearch(globalSearch);
  }, [globalSearch]);

  const qs = useMemo(() => {
    const p = new URLSearchParams();
    if (search.trim()) p.set("search", search.trim());
    if (roleFilter !== "all") p.set("role", roleFilter);
    if (statusFilter !== "all") p.set("account_status", statusFilter);
    p.set("page_size", "50");
    return p.toString();
  }, [search, roleFilter, statusFilter]);

  const dirQuery = useQuery({
    queryKey: ["admin-staff-directory", qs],
    queryFn: () => apiRequest<AdminStaffDirectoryResponse>(`/admin/staff?${qs}`),
  });

  const workloadQuery = useQuery({
    queryKey: ["admin-workload-overview"],
    queryFn: () => apiRequest<AdminWorkloadOverviewResponse>("/admin/workload/overview"),
  });

  const deptWorkloadQuery = useQuery({
    queryKey: ["admin-workload-departments"],
    queryFn: () => apiRequest<DepartmentWorkloadItem[]>("/admin/workload/departments"),
  });

  const unassignedQuery = useQuery({
    queryKey: ["admin-workload-unassigned"],
    queryFn: () => apiRequest<UnassignedWorkItem[]>("/admin/workload/unassigned"),
  });

  const detailQuery = useQuery({
    queryKey: ["admin-staff-detail", selectedStaffId],
    queryFn: () => apiRequest<AdminStaffDetailResponse>(`/admin/staff/${selectedStaffId}`),
    enabled: Boolean(selectedStaffId),
  });

  useEffect(() => {
    if (detailQuery.data) {
      setEditName(detailQuery.data.staff.full_name);
      setEditRole(detailQuery.data.staff.role);
      setAvailStatus(
        detailQuery.data.staff.availability_status === "not_configured"
          ? "available"
          : detailQuery.data.staff.availability_status
      );
      setCapValue(String(detailQuery.data.staff.maximum_active_assignments ?? 10));
    }
  }, [detailQuery.data]);

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ["admin-staff-directory"] });
    void qc.invalidateQueries({ queryKey: ["admin-staff-detail"] });
    void qc.invalidateQueries({ queryKey: ["admin-workload-overview"] });
    void qc.invalidateQueries({ queryKey: ["admin-workload-departments"] });
  };

  const profileMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/staff/${selectedStaffId}`, {
        method: "PATCH",
        body: JSON.stringify({ full_name: editName.trim() }),
      }),
    onSuccess: () => {
      setActionMsg("Staff profile updated.");
      invalidateAll();
    },
  });

  const roleMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/staff/${selectedStaffId}/role`, {
        method: "PATCH",
        body: JSON.stringify({ new_role: editRole, reason: roleReason.trim() }),
      }),
    onSuccess: () => {
      setRoleReason("");
      setActionMsg("Staff role updated.");
      invalidateAll();
    },
    onError: (err) => setActionMsg(err instanceof Error ? err.message : "Role update failed"),
  });

  const availMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/staff/${selectedStaffId}/availability`, {
        method: "PATCH",
        body: JSON.stringify({
          availability_status: availStatus,
          is_available: availStatus === "available",
          reason: "Updated from Admin Workforce",
        }),
      }),
    onSuccess: () => {
      setActionMsg("Availability updated.");
      invalidateAll();
    },
  });

  const capMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/staff/${selectedStaffId}/capacity`, {
        method: "PATCH",
        body: JSON.stringify({
          maximum_active_assignments: Number(capValue),
          reason: "Updated from Admin Workforce",
        }),
      }),
    onSuccess: () => {
      setActionMsg("Capacity updated.");
      invalidateAll();
    },
  });

  const wl = workloadQuery.data;
  const staffList = dirQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">
            Staff, Roles &amp; Workload Management
          </h2>
          <p className="text-sm text-muted-foreground">
            Manage staff profiles, RBAC roles, availability, assignment capacity, and department workloads.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={invalidateAll}>
          <RefreshCw className="mr-1.5 h-4 w-4" />
          Refresh
        </Button>
      </div>

      {/* Workload Summary KPIs */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>Total / Active Staff</span>
              <Users className="h-4 w-4 text-primary" />
            </CardDescription>
            <CardTitle className="text-2xl">
              {wl ? `${wl.total_staff} / ${wl.active_staff}` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Available: {wl?.available_staff ?? 0}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription>Assigned Claims</CardDescription>
            <CardTitle className="text-2xl">{wl?.assigned_claims ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Unassigned claims: {wl?.unassigned_claims ?? 0}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription>Open Exceptions</CardDescription>
            <CardTitle className="text-2xl">{wl?.open_exceptions ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Unassigned exceptions: {wl?.unassigned_exceptions ?? 0}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>Pending Tasks</span>
              <Activity className="h-4 w-4 text-blue-500" />
            </CardDescription>
            <CardTitle className="text-2xl">{wl?.pending_tasks ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="directory">Staff Directory ({dirQuery.data?.total ?? 0})</TabsTrigger>
          <TabsTrigger value="workload">Workload &amp; Unassigned Work</TabsTrigger>
        </TabsList>

        <TabsContent value="directory" className="space-y-4 pt-3">
          <Card>
            <CardContent className="pt-5">
              <div className="grid gap-3 md:grid-cols-4">
                <div className="relative md:col-span-2">
                  <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    aria-label="Search staff directory"
                    placeholder="Search name, code, email, department..."
                    className="pl-8"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
                <Select value={roleFilter} onValueChange={setRoleFilter}>
                  <SelectTrigger><SelectValue placeholder="Role" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Roles</SelectItem>
                    <SelectItem value="claims_officer">Claims Officer</SelectItem>
                    <SelectItem value="underwriter">Underwriter</SelectItem>
                    <SelectItem value="document_verifier">Document Verifier</SelectItem>
                    <SelectItem value="fraud_investigator">Fraud Analyst</SelectItem>
                    <SelectItem value="customer_support">Customer Support</SelectItem>
                    <SelectItem value="finance_manager">Finance Officer</SelectItem>
                    <SelectItem value="operations_supervisor">Operations Supervisor</SelectItem>
                    <SelectItem value="admin">Admin</SelectItem>
                  </SelectContent>
                </Select>
                <Select value={statusFilter} onValueChange={setStatusFilter}>
                  <SelectTrigger><SelectValue placeholder="Status" /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Statuses</SelectItem>
                    <SelectItem value="active">Active</SelectItem>
                    <SelectItem value="suspended">Suspended</SelectItem>
                    <SelectItem value="deactivated">Deactivated</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-5">
              {dirQuery.isLoading ? (
                <p className="py-8 text-center text-sm text-muted-foreground">Loading staff directory...</p>
              ) : staffList.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">No staff members found.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b text-left text-xs text-muted-foreground">
                        <th className="py-2 pr-3 font-medium">Code</th>
                        <th className="py-2 pr-3 font-medium">Name</th>
                        <th className="py-2 pr-3 font-medium">Role</th>
                        <th className="py-2 pr-3 font-medium">Department</th>
                        <th className="py-2 pr-3 font-medium">Status</th>
                        <th className="py-2 pr-3 font-medium">Availability</th>
                        <th className="py-2 pr-3 text-right font-medium">Workload</th>
                        <th className="py-2 text-right font-medium">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {staffList.map((s) => (
                        <tr key={s.staff_id} className="border-b last:border-0">
                          <td className="py-2.5 pr-3 font-mono text-xs">{s.employee_code}</td>
                          <td className="py-2.5 pr-3">
                            <div className="font-medium">{s.full_name}</div>
                            <div className="text-xs text-muted-foreground">{s.work_email}</div>
                          </td>
                          <td className="py-2.5 pr-3 text-xs">{s.role_display_name}</td>
                          <td className="py-2.5 pr-3 text-xs">{s.department_name ?? "Unassigned"}</td>
                          <td className="py-2.5 pr-3">
                            <Badge variant={s.account_status === "active" ? "default" : "destructive"}>
                              {s.account_status}
                            </Badge>
                          </td>
                          <td className="py-2.5 pr-3 text-xs">{s.availability_status}</td>
                          <td className="py-2.5 pr-3 text-right text-xs">
                            {s.active_claims} claims · {s.open_exceptions} exc
                            {s.workload_percentage != null ? ` (${s.workload_percentage}%)` : ""}
                          </td>
                          <td className="py-2.5 text-right">
                            <Button size="sm" variant="outline" onClick={() => setSelectedStaffId(s.staff_id)}>
                              Manage
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="workload" className="space-y-4 pt-3">
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Department Workloads</CardTitle>
              </CardHeader>
              <CardContent>
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-xs text-muted-foreground">
                      <th className="py-2 pr-3">Department</th>
                      <th className="py-2 pr-3 text-right">Staff</th>
                      <th className="py-2 pr-3 text-right">Active Claims</th>
                      <th className="py-2 text-right">Open Exc</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(deptWorkloadQuery.data ?? []).map((d) => (
                      <tr key={d.department_id} className="border-b last:border-0">
                        <td className="py-2 pr-3 font-medium">{d.name}</td>
                        <td className="py-2 pr-3 text-right">{d.staff_count}</td>
                        <td className="py-2 pr-3 text-right">{d.active_claims}</td>
                        <td className="py-2 text-right">{d.open_exceptions}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Unassigned Work Queue</CardTitle>
              </CardHeader>
              <CardContent>
                {(unassignedQuery.data ?? []).length === 0 ? (
                  <p className="py-4 text-sm text-muted-foreground">No unassigned work items.</p>
                ) : (
                  <ul className="space-y-2 text-xs">
                    {(unassignedQuery.data ?? []).slice(0, 15).map((u) => (
                      <li key={`${u.work_type}-${u.id}`} className="flex items-center justify-between rounded border p-2">
                        <span>
                          <Badge variant="outline" className="mr-2 uppercase">{u.work_type}</Badge>
                          <span className="font-mono font-medium">{u.reference}</span>
                        </span>
                        <span className="text-muted-foreground">{u.status_or_severity}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>

      {selectedStaffId && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/50 p-4">
          <Card className="my-8 max-h-[90vh] w-full max-w-2xl overflow-y-auto">
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Shield className="h-4 w-4 text-primary" />
                  {detailQuery.data?.staff.full_name ?? "Loading..."}
                </CardTitle>
                <CardDescription>
                  {detailQuery.data?.staff.work_email} · {detailQuery.data?.staff.role_display_name}
                </CardDescription>
              </div>
              <Button size="sm" variant="ghost" onClick={() => setSelectedStaffId(null)}>
                Close
              </Button>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {actionMsg && (
                <Alert>
                  <AlertTriangle className="h-4 w-4" />
                  <AlertTitle>Update Notice</AlertTitle>
                  <AlertDescription>{actionMsg}</AlertDescription>
                </Alert>
              )}

              {detailQuery.data && (
                <>
                  <div className="space-y-2 rounded-md border p-3">
                    <p className="text-xs font-semibold">Profile Name</p>
                    <div className="flex gap-2">
                      <Input value={editName} onChange={(e) => setEditName(e.target.value)} />
                      <Button size="sm" onClick={() => profileMutation.mutate()}>Save Profile</Button>
                    </div>
                  </div>

                  <div className="space-y-2 rounded-md border p-3">
                    <p className="text-xs font-semibold">Role Assignment (Audited)</p>
                    <Select value={editRole} onValueChange={setEditRole}>
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="claims_officer">Claims Officer</SelectItem>
                        <SelectItem value="underwriter">Underwriter</SelectItem>
                        <SelectItem value="document_verifier">Document Verifier</SelectItem>
                        <SelectItem value="fraud_investigator">Fraud Analyst</SelectItem>
                        <SelectItem value="customer_support">Customer Support</SelectItem>
                        <SelectItem value="finance_manager">Finance Officer</SelectItem>
                        <SelectItem value="operations_supervisor">Operations Supervisor</SelectItem>
                      </SelectContent>
                    </Select>
                    <Input
                      placeholder="Reason for role change..."
                      value={roleReason}
                      onChange={(e) => setRoleReason(e.target.value)}
                    />
                    <Button
                      size="sm"
                      disabled={roleReason.trim().length < 3 || roleMutation.isPending}
                      onClick={() => roleMutation.mutate()}
                    >
                      Update Role
                    </Button>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-2 rounded-md border p-3">
                      <p className="text-xs font-semibold">Availability</p>
                      <Select value={availStatus} onValueChange={setAvailStatus}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent>
                          <SelectItem value="available">Available</SelectItem>
                          <SelectItem value="busy">Busy</SelectItem>
                          <SelectItem value="on_leave">On Leave</SelectItem>
                          <SelectItem value="offline">Offline</SelectItem>
                        </SelectContent>
                      </Select>
                      <Button size="sm" variant="outline" onClick={() => availMutation.mutate()}>
                        Save Availability
                      </Button>
                    </div>
                    <div className="space-y-2 rounded-md border p-3">
                      <p className="text-xs font-semibold">Max Active Capacity</p>
                      <Input
                        type="number"
                        min={1}
                        max={200}
                        value={capValue}
                        onChange={(e) => setCapValue(e.target.value)}
                      />
                      <Button size="sm" variant="outline" onClick={() => capMutation.mutate()}>
                        Save Capacity
                      </Button>
                    </div>
                  </div>

                  <div>
                    <p className="mb-1 text-xs font-semibold">
                      Effective Permissions ({detailQuery.data.permissions.length})
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {detailQuery.data.permissions.map((p) => (
                        <Badge key={p} variant="secondary" className="font-mono text-[10px]">{p}</Badge>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
