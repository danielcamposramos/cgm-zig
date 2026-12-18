//! Consumer of the existing two-module attribution fixture.
const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});
    const heavy = b.createModule(.{ .root_source_file = b.path("heavy.zig") });
    const exe = b.addExecutable(.{
        .name = b.option([]const u8, "name", "Installed executable name") orelse "two-modules",
        .root_module = b.createModule(.{
            .root_source_file = b.path("root.zig"),
            .target = target,
            .optimize = optimize,
            .imports = &.{.{ .name = "heavy", .module = heavy }},
        }),
    });
    b.installArtifact(exe);
}
