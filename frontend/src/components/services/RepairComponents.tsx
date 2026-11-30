import { Calendar, Clock, MapPin, ShieldCheck, UserCheck, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  RepairEventItem,
  RepairJobSummary,
  SurveyorAppointment,
  SurveyorAssignment,
} from "@/types/services";

export function RepairStatusCard({
  repair,
  selected,
  onSelect,
}: {
  repair: RepairJobSummary;
  selected?: boolean;
  onSelect?: () => void;
}) {
  return (
    <Card
      className={
        selected
          ? "border-primary bg-primary/5 transition-colors"
          : "cursor-pointer transition-colors hover:border-primary/50"
      }
      onClick={onSelect}
    >
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-base">
            <Wrench className="h-4 w-4 text-primary" />
            {repair.repair_reference}
          </CardTitle>
          <Badge variant="outline" className="capitalize">
            {repair.repair_status.replaceAll("_", " ")}
          </Badge>
        </div>
        <CardDescription>
          {repair.vehicle_label || "Registered Vehicle"}
          {repair.claim_number ? ` · Claim ${repair.claim_number}` : ""}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-1 text-xs text-muted-foreground">
        <p>
          Garage:{" "}
          <span className="font-medium text-foreground">
            {repair.garage ? repair.garage.name : "Awaiting authorized garage assignment"}
          </span>
        </p>
        <p>
          Estimated completion:{" "}
          {repair.estimated_completion_date
            ? `${new Date(repair.estimated_completion_date).toLocaleDateString("en-IN")} (${repair.estimated_completion_source || "authorized source"})`
            : "Garage has not provided an estimated completion date yet"}
        </p>
        {repair.delay_reason_customer ? (
          <p className="text-amber-700 dark:text-amber-400">
            Delay reported: {repair.delay_reason_customer}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function RepairTimeline({ events }: { events: RepairEventItem[] }) {
  if (events.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">
        No customer-visible repair events have been recorded yet.
      </p>
    );
  }
  return (
    <ol className="space-y-3 border-l-2 border-border pl-4">
      {events.map((evt) => (
        <li key={evt.id} className="relative space-y-0.5">
          <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-primary" />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold capitalize">
              {evt.event_type.replaceAll("_", " ")}
            </span>
            <span className="text-[11px] text-muted-foreground">
              {new Date(evt.created_at).toLocaleString("en-IN")}
            </span>
          </div>
          <p className="text-xs text-foreground">{evt.description}</p>
          <p className="text-[11px] text-muted-foreground">
            Source: {evt.source} · Actor: {evt.actor_type}
          </p>
        </li>
      ))}
    </ol>
  );
}

export function SurveyorInformation({ assignment }: { assignment: SurveyorAssignment | null }) {
  if (!assignment) {
    return (
      <p className="text-xs text-muted-foreground">
        No surveyor has been assigned to this claim yet.
      </p>
    );
  }
  return (
    <div className="space-y-2 rounded-lg border bg-muted/30 p-3 text-xs">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-1.5 font-semibold text-foreground">
          <UserCheck className="h-4 w-4 text-primary" />
          {assignment.surveyor_display_name}
        </span>
        <Badge variant="secondary" className="capitalize">
          {assignment.assignment_status}
        </Badge>
      </div>
      <p className="text-muted-foreground">
        Ref: {assignment.surveyor_reference}
        {assignment.organization_reference ? ` · ${assignment.organization_reference}` : ""}
      </p>
      {assignment.contact_instructions ? (
        <p className="text-muted-foreground">{assignment.contact_instructions}</p>
      ) : null}
    </div>
  );
}

export function SurveyorAppointmentCard({
  appointment,
  onRescheduleClick,
}: {
  appointment: SurveyorAppointment;
  onRescheduleClick?: (appt: SurveyorAppointment) => void;
}) {
  const canReschedule = !["completed", "cancelled", "expired"].includes(
    appointment.appointment_status
  );
  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-sm">
            <Calendar className="h-4 w-4 text-primary" />
            Inspection Appointment
          </CardTitle>
          <Badge variant="outline" className="capitalize">
            {appointment.appointment_status.replaceAll("_", " ")}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-2 text-xs">
        <p className="flex items-center gap-1.5 text-foreground">
          <Clock className="h-3.5 w-3.5 text-muted-foreground" />
          {new Date(appointment.scheduled_at).toLocaleString("en-IN")} ({appointment.timezone})
        </p>
        <p className="flex items-center gap-1.5 text-muted-foreground">
          <MapPin className="h-3.5 w-3.5" />
          {appointment.location}
        </p>
        {appointment.preparation_checklist.length > 0 ? (
          <div className="rounded bg-muted/40 p-2">
            <p className="mb-1 flex items-center gap-1 font-medium text-foreground">
              <ShieldCheck className="h-3.5 w-3.5 text-primary" />
              Preparation Checklist
            </p>
            <ul className="list-disc space-y-0.5 pl-4 text-muted-foreground">
              {appointment.preparation_checklist.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}
        {canReschedule && onRescheduleClick ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onRescheduleClick(appointment)}
          >
            Request Reschedule
          </Button>
        ) : null}
      </CardContent>
    </Card>
  );
}
