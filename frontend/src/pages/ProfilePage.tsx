import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ProfileCompletionCard } from "@/components/dashboard/ProfileCompletionCard";
import { AvatarUploader } from "@/components/profile/AvatarUploader";
import { ProfileForm } from "@/components/profile/ProfileForm";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import type { CustomerProfileData } from "@/types/dashboard";

export function ProfilePage() {
  const { authContext, session, refreshAuth } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const profileQuery = useQuery({
    queryKey: ["customer-profile", userScope],
    queryFn: () => apiRequest<CustomerProfileData>("/customer/profile"),
    enabled: Boolean(session),
  });

  const handleProfileUpdated = (updated: CustomerProfileData) => {
    queryClient.setQueryData(["customer-profile", userScope], updated);
    void queryClient.invalidateQueries({ queryKey: ["customer-dashboard", userScope] });
    void refreshAuth();
  };

  return (
    <AppShell
      title="My Profile & Account"
      avatarUrl={profileQuery.data?.avatar_url}
    >
      {profileQuery.isLoading ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-4">
            <LoadingSkeleton className="h-56 w-full" />
            <LoadingSkeleton className="h-44 w-full" />
          </div>
          <LoadingSkeleton className="h-[520px] w-full lg:col-span-2" />
        </div>
      ) : profileQuery.isError || !profileQuery.data ? (
        <SectionErrorState
          title="Unable to load customer profile"
          message={
            profileQuery.error instanceof ApiClientError
              ? profileQuery.error.message
              : "Could not retrieve your customer profile from the backend."
          }
          onRetry={() => void profileQuery.refetch()}
          retrying={profileQuery.isFetching}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6">
            <AvatarUploader profile={profileQuery.data} onProfileUpdated={handleProfileUpdated} />
            <ProfileCompletionCard
              completion={profileQuery.data.profile_completion}
              showCta={false}
            />
            <Card>
              <CardContent className="flex items-center justify-between p-4 text-xs">
                <span className="flex items-center gap-2 text-muted-foreground">
                  <Calendar className="h-4 w-4" aria-hidden="true" />
                  Account Created
                </span>
                <span className="font-medium text-foreground">
                  {new Date(profileQuery.data.created_at).toLocaleDateString()}
                </span>
              </CardContent>
            </Card>
          </div>

          <div className="lg:col-span-2">
            <ProfileForm profile={profileQuery.data} onSaved={handleProfileUpdated} />
          </div>
        </div>
      )}
    </AppShell>
  );
}
