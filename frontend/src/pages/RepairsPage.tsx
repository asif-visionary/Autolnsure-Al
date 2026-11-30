import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, ShieldCheck, Truck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  RepairStatusCard,
  RepairTimeline,
  SurveyorAppointmentCard,
  SurveyorInformation,
} from "@/components/services/RepairComponents";
import { ServiceEmptyState, ServiceErrorState } from "@/components/services/ServiceShared";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type {
  RepairJobDetail,
  RepairJobSummary,
  SurveyorAppointment,
  SurveyorAssignment,
} from "@/types/services";

export function RepairsPage() {
  const queryClient = useQueryClient();
  const [selectedRepairId, setSelectedRepairId] = useState<string | null>(null);
  const [rescheduleTarget, setRescheduleTarget] = useState<SurveyorAppointment | null>(null);
  const [rescheduleAt, setRescheduleAt] = useState("");
  const [rescheduleReason, setRescheduleReason] = useState("");
  const [banner, setBanner] = useState<string | null>(null);

  const repairsQuery = useQuery({
    queryKey: ["customer-repairs"],
    queryFn: () => apiRequest<RepairJobSummary[]>("/customer/repairs"),
  });

  const appointmentsQuery = useQuery({
    queryKey: ["customer-surveyor-appointments"],
    queryFn: () => apiRequest<SurveyorAppointment[]>("/customer/surveyor-appointments"),
  });

  const activeId = selectedRepairId ?? repairsQuery.data?.[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["customer-repair-detail", activeId],
    queryFn: () => apiRequest<RepairJobDetail>(`/customer/repairs/${activeId}`),
    enabled: Boolean(activeId),
  });

  const surveyorQuery = useQuery({
    queryKey: ["claim-surveyor", detailQuery.data?.claim_id],
    queryFn: () =>
      apiRequest<{
        claim_id: string;
        assignment: SurveyorAssignment | null;
        appointments: SurveyorAppointment[];
      }>(`/customer/claims/${detailQuery.data?.claim_id}/surveyor`),
    enabled: Boolean(detailQuery.data?.claim_id),
  });

  const ackMutation = useMutation({
    mutationFn: (payload: { repairId: string; action: "confirm_delivered" | "dispute_delivery" }) =>
      apiRequest(`/customer/repairs/${payload.repairId}/delivery/acknowledge`, {
        method: "POST",
        body: JSON.stringify({ action: payload.action }),
      }),
    onSuccess: () => {
      setBanner("Vehicle delivery status updated.");
      void queryClient.invalidateQueries({ queryKey: ["customer-repair-detail", activeId] });
      void queryClient.invalidateQueries({ queryKey: ["customer-repairs"] });
    },
  });

  const rescheduleMutation = useMutation({
    mutationFn: (payload: { id: string; requested_scheduled_at: string; reason: string }) =>
      apiRequest(`/customer/surveyor-appointments/${payload.id}/reschedule-requests`, {
        method: "POST",
        body: JSON.stringify({
          requested_scheduled_at: new Date(payload.requested_scheduled_at).toISOString(),
          timezone: "Asia/Kolkata",
          reason: payload.reason,
        }),
      }),
    onSuccess: () => {
      setBanner("Reschedule request submitted for surveyor confirmation.");
      setRescheduleTarget(null);
      setRescheduleAt("");
      setRescheduleReason("");
      void queryClient.invalidateQueries({ queryKey: ["customer-surveyor-appointments"] });
      void queryClient.invalidateQueries({ queryKey: ["claim-surveyor"] });
    },
  });

  const repairs = repairsQuery.data ?? [];
  const detail = detailQuery.data;

  return (
    <AppShell title="Repair & Surveyor Tracking">
      <div className="space-y-6">
        {banner ? (
          <Alert>
            <CheckCircle2 className="h-4 w-4" />
            <AlertTitle>Update recorded</AlertTitle>
            <AlertDescription>{banner}</AlertDescription>
          </Alert>
        ) : null}

        {repairsQuery.isError ? (
          <ServiceErrorState message="Could not load repair records." />
        ) : repairsQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading repair records...</p>
        ) : repairs.length === 0 ? (
          <ServiceEmptyState
            title="No active repair jobs yet"
            description="Repair tracking begins once an authorized garage or surveyor workflow is initialized for an active claim."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-3">
              <h2 className="text-sm font-semibold">Your Repair Jobs</h2>
              {repairs.map((r) => (
                <RepairStatusCard
                  key={r.id}
                  repair={r}
                  selected={r.id === activeId}
                  onSelect={() => setSelectedRepairId(r.id)}
                />
              ))}
            </div>

            <div className="space-y-4 lg:col-span-2">
              {detail ? (
                <>
                  <Card>
                    <CardHeader>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <CardTitle>{detail.repair_reference}</CardTitle>
                          <CardDescription>
                            {detail.vehicle_label} · Claim {detail.claim_number || detail.claim_id}
                          </CardDescription>
                        </div>
                        <Badge className="capitalize">
                          {detail.repair_status.replaceAll("_", " ")}
                        </Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-4">
                      <div>
                        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                          Event-Driven Repair Timeline
                        </h3>
                        <RepairTimeline events={detail.timeline} />
                      </div>
                    </CardContent>
                  </Card>

                  <div className="grid gap-4 md:grid-cols-2">
                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-sm">
                          <FileText className="h-4 w-4 text-primary" />
                          Repair Estimates ({detail.estimates.length})
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-2 text-xs">
                        {detail.estimates.length === 0 ? (
                          <p className="text-muted-foreground">
                            Garage has not submitted a repair estimate yet.
                          </p>
                        ) : (
                          detail.estimates.map((e) => (
                            <div key={e.id} className="rounded border p-2">
                              <div className="flex justify-between font-medium">
                                <span>
                                  {e.estimate_reference} (v{e.estimate_version})
                                </span>
                                <span>{formatPaiseINR(e.estimate_amount_paise)}</span>
                              </div>
                              <p className="text-muted-foreground">
                                Source: {e.submitted_by} · Status: {e.estimate_status}
                              </p>
                            </div>
                          ))
                        )}
                      </CardContent>
                    </Card>

                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-sm">
                          <ShieldCheck className="h-4 w-4 text-primary" />
                          Repair Approvals ({detail.approvals.length})
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-2 text-xs">
                        {detail.approvals.length === 0 ? (
                          <p className="text-muted-foreground">
                            No insurer repair authorization recorded yet.
                          </p>
                        ) : (
                          detail.approvals.map((a) => (
                            <div key={a.id} className="rounded border p-2">
                              <div className="flex justify-between font-medium">
                                <span className="capitalize">
                                  {a.approval_status.replaceAll("_", " ")}
                                </span>
                                <span>{formatPaiseINR(a.approved_amount_paise)}</span>
                              </div>
                              <p className="text-muted-foreground">
                                Authority: {a.authorization_source}
                              </p>
                              {a.approved_scope ? <p>{a.approved_scope}</p> : null}
                            </div>
                          ))
                        )}
                      </CardContent>
                    </Card>
                  </div>

                  {detail.delivery ? (
                    <Card>
                      <CardHeader className="pb-2">
                        <div className="flex items-center justify-between">
                          <CardTitle className="flex items-center gap-2 text-sm">
                            <Truck className="h-4 w-4 text-primary" />
                            Vehicle Delivery Status
                          </CardTitle>
                          <Badge variant="outline" className="capitalize">
                            {detail.delivery.delivery_status.replaceAll("_", " ")}
                          </Badge>
                        </div>
                      </CardHeader>
                      <CardContent className="space-y-2 text-xs">
                        <p>
                          Quality inspection:{" "}
                          <span className="font-medium capitalize">
                            {detail.delivery.quality_check_status}
                          </span>
                        </p>
                        {detail.delivery.pickup_location ? (
                          <p>Pickup location: {detail.delivery.pickup_location}</p>
                        ) : null}
                        {["ready_for_pickup", "delivery_scheduled", "handover_pending"].includes(
                          detail.delivery.delivery_status
                        ) ? (
                          <div className="flex flex-wrap gap-2 pt-2">
                            <Button
                              size="sm"
                              disabled={ackMutation.isPending}
                              onClick={() =>
                                ackMutation.mutate({
                                  repairId: detail.id,
                                  action: "confirm_delivered",
                                })
                              }
                            >
                              Confirm Vehicle Delivered
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={ackMutation.isPending}
                              onClick={() =>
                                ackMutation.mutate({
                                  repairId: detail.id,
                                  action: "dispute_delivery",
                                })
                              }
                            >
                              Report Delivery Issue
                            </Button>
                          </div>
                        ) : null}
                      </CardContent>
                    </Card>
                  ) : null}
                </>
              ) : null}
            </div>
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Surveyor Assignment & Inspection Appointments</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {surveyorQuery.data?.assignment ? (
              <SurveyorInformation assignment={surveyorQuery.data.assignment} />
            ) : null}
            {(appointmentsQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No surveyor inspection appointments scheduled yet.
              </p>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {(appointmentsQuery.data ?? []).map((appt) => (
                  <SurveyorAppointmentCard
                    key={appt.id}
                    appointment={appt}
                    onRescheduleClick={(target) => setRescheduleTarget(target)}
                  />
                ))}
              </div>
            )}

            {rescheduleTarget ? (
              <form
                className="space-y-2 rounded-lg border bg-muted/30 p-3 text-xs"
                onSubmit={(e) => {
                  e.preventDefault();
                  rescheduleMutation.mutate({
                    id: rescheduleTarget.id,
                    requested_scheduled_at: rescheduleAt,
                    reason: rescheduleReason,
                  });
                }}
              >
                <p className="font-semibold">Request Appointment Reschedule</p>
                <div className="grid gap-2 md:grid-cols-2">
                  <Input
                    type="datetime-local"
                    value={rescheduleAt}
                    onChange={(e) => setRescheduleAt(e.target.value)}
                    required
                  />
                  <Input
                    placeholder="Reason for rescheduling..."
                    value={rescheduleReason}
                    onChange={(e) => setRescheduleReason(e.target.value)}
                    required
                    minLength={5}
                  />
                </div>
                <div className="flex gap-2">
                  <Button type="submit" size="sm" disabled={rescheduleMutation.isPending}>
                    Submit Reschedule Request
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setRescheduleTarget(null)}
                  >
                    Cancel
                  </Button>
                </div>
              </form>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
