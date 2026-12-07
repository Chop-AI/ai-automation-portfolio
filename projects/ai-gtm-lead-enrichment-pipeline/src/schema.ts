import { z } from "zod";

export const AssessmentSchema = z.object({
  icpScore: z.number().int().min(0).max(100),
  pains: z.array(z.string().min(3)).min(1).max(5),
  tone: z.enum(["direct", "consultative", "friendly"]),
  subject: z.string().min(8).max(90),
  body: z.string().min(40).max(900),
  disqualifyReason: z.string().min(3).nullable(),
});

export type Assessment = z.infer<typeof AssessmentSchema>;
