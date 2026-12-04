export type TemplatePosition = "top" | "upper_center" | "center" | "lower_center" | "bottom" | "custom";
export type LogoPosition = "top_left" | "top_right" | "bottom_left" | "bottom_right" | "custom";
export type TextAlignment = "left" | "center" | "right";

export type HeadlineSettings = {
  font_family: string;
  font_asset: string | null;
  font_size: number;
  font_weight: "normal" | "bold";
  color: string;
  highlight_color: string;
  alignment: TextAlignment;
  position: TemplatePosition;
  x: number;
  y: number;
  line_spacing: number;
  letter_spacing: number;
  outline_enabled: boolean;
  outline_color: string;
  outline_width: number;
  shadow_enabled: boolean;
  shadow_color: string;
  shadow_offset: number;
  background_enabled: boolean;
  background_color: string;
  background_opacity: number;
  background_padding: number;
  margin_left_percent: number;
  margin_right_percent: number;
};

export type BrandingSettings = {
  page_name: string; username: string; logo_asset_filename: string | null;
  verified_badge_enabled: boolean; verified_badge_filename: string | null;
  logo_size_percent: number; logo_opacity: number; horizontal_margin_percent: number;
  vertical_position_percent: number; name_font_size_percent: number; username_font_size_percent: number;
  badge_size_percent: number; badge_x_percent: number; page_name_color: string; username_color: string;
};

export type OriginalHeaderSettings = { unit: "percentage" | "pixels"; height_pixels: number; height_percent: number };

export type LogoSettings = {
  asset_filename: string | null;
  size_percent: number;
  opacity: number;
  position: LogoPosition;
  x: number;
  y: number;
};

export type UsernameSettings = {
  text: string;
  font_family: string;
  font_asset: string | null;
  font_size: number;
  color: string;
  position: TemplatePosition;
  alignment: TextAlignment;
  x: number;
  y: number;
  background_enabled: boolean;
  background_color: string;
  background_opacity: number;
  include_logo_icon: boolean;
};

export type VideoSettings = {
  codec: "libx264";
  output_format: "mp4";
  quality: "high" | "balanced" | "small";
  preserve_aspect_ratio: boolean;
};

export type TemplateSettings = {
  branding_settings: BrandingSettings;
  original_header_settings: OriginalHeaderSettings;
  headline_settings: HeadlineSettings;
  logo_settings: LogoSettings;
  username_settings: UsernameSettings;
  video_settings: VideoSettings;
};

export type BrandTemplate = TemplateSettings & {
  id: string;
  name: string;
  is_default: boolean;
  created_at: string;
  updated_at: string;
};

export type FontOption = { family: string; file: string };

export const defaultTemplateSettings: TemplateSettings = {
  branding_settings: { page_name: "Airoboticworld", username: "@airoboticworld", logo_asset_filename: null, verified_badge_enabled: true, verified_badge_filename: null, logo_size_percent: 16.67, logo_opacity: 1, horizontal_margin_percent: 7.7, vertical_position_percent: 35.6, name_font_size_percent: 5.45, username_font_size_percent: 4.1, badge_size_percent: 5.45, badge_x_percent: 43.8, page_name_color: "#FFFFFF", username_color: "#AEB4BE" },
  original_header_settings: { unit: "percentage", height_pixels: 660, height_percent: 34.375 },
  headline_settings: {
    font_family: "",
    font_asset: null,
    font_size: 4.3,
    font_weight: "normal",
    color: "#FFFFFF",
    highlight_color: "#00D5FF",
    alignment: "left",
    position: "top",
    x: 0.0769,
    y: 0.652,
    line_spacing: 1.12,
    letter_spacing: 0,
    outline_enabled: true,
    outline_color: "#000000",
    outline_width: 3,
    shadow_enabled: true,
    shadow_color: "#000000",
    shadow_offset: 3,
    background_enabled: false,
    background_color: "#000000",
    background_opacity: 0.55,
    background_padding: 18,
    margin_left_percent: 7.7,
    margin_right_percent: 7.7,
  },
  logo_settings: { asset_filename: null, size_percent: 14, opacity: 0.9, position: "top_right", x: 0.9, y: 0.08 },
  username_settings: {
    text: "",
    font_family: "",
    font_asset: null,
    font_size: 2.8,
    color: "#FFFFFF",
    position: "bottom",
    alignment: "center",
    x: 0.5,
    y: 0.94,
    background_enabled: true,
    background_color: "#000000",
    background_opacity: 0.45,
    include_logo_icon: false,
  },
  video_settings: { codec: "libx264", output_format: "mp4", quality: "high", preserve_aspect_ratio: true },
};
