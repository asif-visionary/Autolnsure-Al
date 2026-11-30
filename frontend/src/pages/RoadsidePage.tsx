import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import {
  AssistanceRequestForm,
  AssistanceTrackingCard,
  EmergencyContactCard,
  RoadsideServiceCard,
} from "@/components/services/RoadsideComponents";
import { ServiceEmptyState, ServiceErrorState } from "@/components/services/ServiceShared";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { apiRequest } from "@/lib/api";
import type {
  EmergencyContactsResponse,
  RoadsideRequestItem,
  RoadsideServicesResponse,
} from "@/types/services";

interface VehicleOption {
  id: string;
  registration_number: string;
  make: string;
  model: string;
}

interface PolicyOption {
  id: string;
  vehicle_id: string;
  policy_number_masked: string | null;
  insurer_name: string;
}

export function RoadsidePage() {
  const queryClient = useQueryClient();
  const [selectedType, setSelectedType] = useState<"towing" | "battery" | "minor_repair">("towing");
  const [banner, setBanner] = useState<string | null>(null);

  const servicesQuery = useQuery({
    queryKey: ["roadside-services"],
    queryFn: () => apiRequest<RoadsideServicesResponse>("/customer/roadside-assistance/services"),
  });

  const contactsQuery = useQuery({
    queryKey: ["emergency-contacts"],
    queryFn: () => apiRequest<EmergencyContactsResponse>("/customer/emergency-contacts"),
  });

  const vehiclesQuery = useQuery({
    queryKey: ["vehicles-list"],
    queryFn: () => apiRequest<VehicleOption[]>("/customer/vehicles"),
  });

  const policiesQuery = useQuery({
    queryKey: ["policies-list"],
    queryFn: () => apiRequest<PolicyOption[]>("/customer/policies"),
  });

  const requestsQuery = useQuery({
    queryKey: ["roadside-requests"],
    queryFn: () => apiRequest<RoadsideRequestItem[]>("/customer/roadside-assistance/requests"),
  });

  const createMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiRequest<RoadsideRequestItem>("/customer/roadside-assistance/requests", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(payload),
      }),
    onSuccess: (created) => {
      setBanner(
        `Request ${created.public_request_reference} recorded (${created.request_status.replaceAll("_", " ")}).`
      );
      void queryClient.invalidateQueries({ queryKey: ["roadside-requests"] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (requestId: string) =>
      apiRequest(`/customer/roadside-assistance/requests/${requestId}/cancellation-requests`, {
        method: "POST",
        body: JSON.stringify({ reason: "Customer cancelled via portal" }),
      }),
    onSuccess: () => {
      setBanner("Roadside assistance request cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["roadside-requests"] });
    },
  });

  const vehicleOptions = (vehiclesQuery.data ?? []).map((v) => ({
    id: v.id,
    label: `${v.make} ${v.model} (${v.registration_number})`,
  }));

  const policyOptions = (policiesQuery.data ?? []).map((p) => ({
    id: p.id,
    vehicle_id: p.vehicle_id,
    label: `${p.insurer_name} (${p.policy_number_masked || p.id.slice(0, 8)})`,
  }));

  return (
    <AppShell title="Roadside Assistance & Emergency">
      <div className="space-y-6">
        {contactsQuery.data ? (
          <EmergencyContactCard
            disclaimer={contactsQuery.data.disclaimer}
            contacts={contactsQuery.data.contacts}
          />
        ) : null}

        {servicesQuery.data ? (
          <Alert>
            <AlertTitle>Service Provider Status</AlertTitle>
            <AlertDescription className="text-xs">{servicesQuery.data.notice}</AlertDescription>
          </Alert>
        ) : null}

        {banner ? (
          <Alert>
            <AlertDescription>{banner}</AlertDescription>
          </Alert>
        ) : null}

        {createMutation.isError ? (
          <ServiceErrorState
            title="Could not submit assistance request"
            message={(createMutation.error as Error)?.message || "Please verify details and try again."}
          />
        ) : null}

        <div className="grid gap-3 md:grid-cols-3">
          {(servicesQuery.data?.services ?? []).map((svc) => (
            <RoadsideServiceCard
              key={svc.service_type}
              service={svc}
              selected={selectedType === svc.service_type}
              onSelect={() =>
                setSelectedType(svc.service_type as "towing" | "battery" | "minor_repair")
              }
            />
          ))}
        </div>

        <AssistanceRequestForm
          vehicles={vehicleOptions}
          policies={policyOptions}
          assistanceType={selectedType}
          isSubmitting={createMutation.isPending}
          onSubmit={(payload) => createMutation.mutate(payload)}
        />

        <div className="space-y-3">
          <h2 className="text-sm font-semibold">Your Assistance Requests</h2>
          {(requestsQuery.data ?? []).length === 0 ? (
            <ServiceEmptyState
              title="No roadside requests yet"
              description="Submitted towing, battery, or minor repair requests appear here with real backend dispatch status."
            />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {(requestsQuery.data ?? []).map((req) => (
                <AssistanceTrackingCard
                  key={req.id}
                  request={req}
                  isCancelling={cancelMutation.isPending}
                  onCancel={(id) => cancelMutation.mutate(id)}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
