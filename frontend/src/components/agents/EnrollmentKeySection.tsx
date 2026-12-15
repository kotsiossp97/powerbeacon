import { useAuthStore } from "@/auth/useAuth";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { CodeBlock } from "@/components/ui/code-block";
import { useState } from "react";
import { toast } from "sonner";
import { useAgentEnrollment } from "./useAgentEnrollment";

const EnrollmentKeySection = ({
  enrollment,
  loading,
  forbidden,
  error,
  onRotate,
}: Omit<ReturnType<typeof useAgentEnrollment>, "rotate"> & {
  onRotate: () => Promise<unknown>;
}) => {
  const isSuperuser = useAuthStore((state) => state.user?.role === "superuser");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [rotating, setRotating] = useState(false);

  const handleRotate = async () => {
    setRotating(true);
    try {
      await onRotate();
      toast.success("Enrollment key rotated");
      setConfirmOpen(false);
    } catch {
      toast.error("Failed to rotate the enrollment key");
    } finally {
      setRotating(false);
    }
  };

  if (loading) return null;

  if (forbidden || error || !enrollment) {
    return (
      <Alert>
        <AlertDescription>
          {forbidden
            ? "Agents need an enrollment key to register. Ask an admin for it and replace <enrollment-key> in the commands below."
            : error}
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold">Enrollment Key</h3>
      <p className="text-muted-foreground text-sm">
        Agents must present this key to register. It is already included in the
        commands below. Treat it like a password.
      </p>
      <CodeBlock code={enrollment.key} language="text" />
      {enrollment.managed_by_env ? (
        <p className="text-muted-foreground text-xs">
          This key is set by the AGENT_ENROLLMENT_KEY environment variable on
          the server. Change it there to rotate it.
        </p>
      ) : (
        isSuperuser && (
          <>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirmOpen(true)}
            >
              Rotate key
            </Button>
            <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Rotate enrollment key?</AlertDialogTitle>
                  <AlertDialogDescription>
                    Running agents keep working, but any agent that restarts
                    with the old key will fail to register until you update its
                    key.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel disabled={rotating}>
                    Cancel
                  </AlertDialogCancel>
                  <AlertDialogAction onClick={handleRotate} disabled={rotating}>
                    {rotating ? "Rotating..." : "Rotate"}
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </>
        )
      )}
    </div>
  );
};

export default EnrollmentKeySection;
