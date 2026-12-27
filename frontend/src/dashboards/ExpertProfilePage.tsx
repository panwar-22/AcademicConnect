import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink } from "lucide-react";
import { Link } from "react-router-dom";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { VerificationBadge } from "@/components/shared/VerificationBadge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/apiClient";
import { expertsApi, taxonomyApi } from "@/services/marketplaceApi";
import type { AvailabilityStatus, FeeType, WorkMode } from "@/types/api";

export function ExpertProfilePage() {
  const queryClient = useQueryClient();
  const { refreshUser } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const profileQuery = useQuery({
    queryKey: ["expert", "me"],
    queryFn: expertsApi.me,
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  });

  const skillsQuery = useQuery({
    queryKey: ["taxonomy", "skills"],
    queryFn: taxonomyApi.skills,
  });

  const [headline, setHeadline] = useState("");
  const [bio, setBio] = useState("");
  const [qualification, setQualification] = useState("");
  const [currentOrg, setCurrentOrg] = useState("");
  const [yearsExp, setYearsExp] = useState("0");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [pinCode, setPinCode] = useState("");
  const [workMode, setWorkMode] = useState<WorkMode>("HYBRID");
  const [expectedFee, setExpectedFee] = useState("");
  const [feeType, setFeeType] = useState<FeeType>("PER_DAY");
  const [availability, setAvailability] = useState<AvailabilityStatus>("AVAILABLE");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [isPublic, setIsPublic] = useState(true);
  const [selectedSkills, setSelectedSkills] = useState<string[]>([]);

  useEffect(() => {
    const p = profileQuery.data;
    if (!p) return;
    setHeadline(p.headline);
    setBio(p.bio ?? "");
    setQualification(p.qualification);
    setCurrentOrg(p.current_organization ?? "");
    setYearsExp(String(p.years_experience));
    setCity(p.city);
    setStateName(p.state);
    setPinCode(p.pin_code ?? "");
    setWorkMode(p.work_mode);
    setExpectedFee(p.expected_fee !== null ? String(p.expected_fee) : "");
    setFeeType(p.fee_type);
    setAvailability(p.availability_status);
    setLinkedinUrl(p.linkedin_url ?? "");
    setIsPublic(p.is_public);
    setSelectedSkills(p.skills.map((s) => s.id));
  }, [profileQuery.data]);

  const saveMutation = useMutation({
    mutationFn: async () => {
      const saved = await expertsApi.upsert({
        headline,
        bio: bio.trim() || null,
        qualification,
        current_organization: currentOrg.trim() || null,
        years_experience: Number(yearsExp) || 0,
        areas_of_expertise: [],
        city,
        state: stateName,
        pin_code: pinCode.trim() || null,
        work_mode: workMode,
        expected_fee: expectedFee.trim() ? Number(expectedFee) : null,
        fee_type: feeType,
        availability_status: availability,
        linkedin_url: linkedinUrl.trim() || null,
        portfolio_urls: [],
        is_public: isPublic,
      });
      await expertsApi.updateSkills(selectedSkills);
      return saved;
    },
    onSuccess: async () => {
      setError(null);
      setMessage("Expert profile saved successfully.");
      await queryClient.invalidateQueries({ queryKey: ["expert", "me"] });
      await refreshUser();
    },
    onError: (err) => {
      setMessage(null);
      setError(err instanceof ApiError ? err.message : "Failed to save expert profile.");
    },
  });

  const toggleSkill = (id: string) => {
    setSelectedSkills((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  return (
    <DashboardLayout
      title="Expert Profile"
      subtitle="Showcase your expertise, fees, and availability. Personal email and PIN code remain private."
    >
      {profileQuery.data && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-3.5">
          <div className="flex flex-wrap gap-2">
            {profileQuery.data.verification_claims.length === 0 ? (
              <VerificationBadge status="UNVERIFIED" label="EXPERT" />
            ) : (
              profileQuery.data.verification_claims.map((c) => (
                <VerificationBadge
                  key={c.claim_type}
                  label={c.claim_type}
                  status={c.status}
                />
              ))
            )}
          </div>
          <Link
            to={`/experts/${profileQuery.data.slug}`}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-navy-800 hover:underline"
          >
            Preview public profile
            <ExternalLink className="h-4 w-4" />
          </Link>
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          saveMutation.mutate();
        }}
        className="space-y-6 rounded-xl border border-slate-200 bg-white p-6"
      >
        {message && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            {message}
          </div>
        )}
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5 md:col-span-2">
            <Label htmlFor="headline">Professional headline *</Label>
            <Input
              id="headline"
              required
              placeholder="AI & Generative AI Workshop Trainer"
              value={headline}
              onChange={(e) => setHeadline(e.target.value)}
            />
          </div>

          <div className="space-y-1.5 md:col-span-2">
            <Label htmlFor="bio">Bio</Label>
            <textarea
              id="bio"
              rows={3}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-navy-700 focus:outline-none focus:ring-2 focus:ring-navy-700/15"
              placeholder="Summarize your teaching, workshop, and research experience..."
              value={bio}
              onChange={(e) => setBio(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="qualification">Highest qualification *</Label>
            <Input
              id="qualification"
              required
              placeholder="M.Tech / PhD in Computer Science"
              value={qualification}
              onChange={(e) => setQualification(e.target.value)}
            />
            <p className="text-xs text-amber-700">
              Changing your qualification or current organization reopens any verified claim for re-review.
            </p>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="currentOrg">Current organization</Label>
            <Input
              id="currentOrg"
              placeholder="Indore AI Labs / University"
              value={currentOrg}
              onChange={(e) => setCurrentOrg(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="yearsExp">Years of experience</Label>
            <Input
              id="yearsExp"
              type="number"
              min={0}
              max={70}
              value={yearsExp}
              onChange={(e) => setYearsExp(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="workMode">Preferred working mode</Label>
            <select
              id="workMode"
              value={workMode}
              onChange={(e) => setWorkMode(e.target.value as WorkMode)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="HYBRID">Hybrid</option>
              <option value="OFFLINE">Offline</option>
              <option value="ONLINE">Online</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="city">City *</Label>
            <Input
              id="city"
              required
              placeholder="Indore"
              value={city}
              onChange={(e) => setCity(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="state">State *</Label>
            <Input
              id="state"
              required
              placeholder="Madhya Pradesh"
              value={stateName}
              onChange={(e) => setStateName(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="pinCode">PIN code (private)</Label>
            <Input
              id="pinCode"
              placeholder="452001"
              value={pinCode}
              onChange={(e) => setPinCode(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="availability">Availability</Label>
            <select
              id="availability"
              value={availability}
              onChange={(e) => setAvailability(e.target.value as AvailabilityStatus)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="AVAILABLE">Available</option>
              <option value="LIMITED">Limited availability</option>
              <option value="UNAVAILABLE">Currently unavailable</option>
            </select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="expectedFee">Expected fee (INR)</Label>
            <Input
              id="expectedFee"
              type="number"
              min={0}
              placeholder="10000"
              value={expectedFee}
              onChange={(e) => setExpectedFee(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="feeType">Fee type</Label>
            <select
              id="feeType"
              value={feeType}
              onChange={(e) => setFeeType(e.target.value as FeeType)}
              className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
            >
              <option value="PER_DAY">Per day</option>
              <option value="FIXED">Fixed</option>
              <option value="PER_HOUR">Per hour</option>
              <option value="PER_SESSION">Per session</option>
              <option value="NEGOTIABLE">Negotiable</option>
            </select>
          </div>

          <div className="space-y-1.5 md:col-span-2">
            <Label htmlFor="linkedin">LinkedIn URL</Label>
            <Input
              id="linkedin"
              type="url"
              placeholder="https://linkedin.com/in/your-profile"
              value={linkedinUrl}
              onChange={(e) => setLinkedinUrl(e.target.value)}
            />
          </div>
        </div>

        <div className="space-y-2">
          <Label>Skills</Label>
          <div className="flex flex-wrap gap-2">
            {(skillsQuery.data ?? []).map((skill) => {
              const active = selectedSkills.includes(skill.id);
              return (
                <button
                  key={skill.id}
                  type="button"
                  onClick={() => toggleSkill(skill.id)}
                  className={cn(
                    "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                    active
                      ? "border-emerald-600 bg-emerald-600 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
                  )}
                >
                  {skill.name}
                </button>
              );
            })}
          </div>
        </div>

        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={isPublic}
            onChange={(e) => setIsPublic(e.target.checked)}
            className="h-4 w-4 rounded accent-navy-800"
          />
          Allow institutions to discover my public expert profile
        </label>

        <Button type="submit" disabled={saveMutation.isPending}>
          {saveMutation.isPending ? "Saving…" : "Save expert profile"}
        </Button>
      </form>
    </DashboardLayout>
  );
}
