from __future__ import annotations

import random
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands
from lavalink.filters import Timescale

from cogs.comms._trackcont import FILTER_FUNCTIONS, cooldown_manager

if TYPE_CHECKING:
    from manage import Bot


FILTER_CHOICES = [
    app_commands.Choice(name="Reset", value="reset"),
    app_commands.Choice(name="Lofi", value="Lofi"),
    app_commands.Choice(name="Karaoke", value="Karaoke"),
    app_commands.Choice(name="Nightcore", value="Nightcore"),
    app_commands.Choice(name="Slowed / Reverb", value="Slowed/Reverb"),
    app_commands.Choice(name="Treble", value="Treble"),
    app_commands.Choice(name="Bass Boost", value="Bass Boost"),
    app_commands.Choice(name="8D", value="8D"),
    app_commands.Choice(name="Distorted", value="Distorted"),
    app_commands.Choice(name="Vibrato", value="Vibrato"),
    app_commands.Choice(name="Tremolo", value="Tremolo"),
    app_commands.Choice(name="Vaporwave", value="Vaporwave"),
]


class PlayerControls(commands.Cog):
    def __init__(self, bot: Bot):
        self.bot = bot

    def _active_player(self, interaction: discord.Interaction):
        guild = interaction.guild
        if not guild:
            return None, "This command can only be used in a server."

        player = self.bot.get_player(guild.id)
        if not guild.voice_client or not player or not player.current:
            return None, "No track is currently playing."

        voice = getattr(interaction.user, "voice", None)
        if not voice or not voice.channel or player.channel_id != voice.channel.id:
            return None, "You must be in the voice channel where the bot is playing."

        return player, None

    async def _respond_with_player(self, interaction: discord.Interaction):
        player, error = self._active_player(interaction)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
        return player

    @app_commands.command(name="volume", description="Set the music player volume.")
    @app_commands.guild_only()
    async def volume(
        self,
        interaction: discord.Interaction,
        level: app_commands.Range[int, 1, 200],
    ):
        player = await self._respond_with_player(interaction)
        if not player:
            return

        await player.set_volume(level)
        await interaction.response.send_message(f"Volume set to **{level}%**.")

    @app_commands.command(name="speed", description="Set playback speed from 0.5x to 2x.")
    @app_commands.guild_only()
    async def speed(
        self,
        interaction: discord.Interaction,
        rate: app_commands.Range[float, 0.5, 2.0],
    ):
        player = await self._respond_with_player(interaction)
        if not player:
            return

        await player.set_filters(Timescale(speed=rate, pitch=1.0))
        await interaction.response.send_message(f"Playback speed set to **{rate:g}x**.")

    @app_commands.command(name="rewind", description="Seek backward in the current song.")
    @app_commands.guild_only()
    async def rewind(
        self,
        interaction: discord.Interaction,
        seconds: app_commands.Range[int, 1, 300] = 10,
    ):
        player = await self._respond_with_player(interaction)
        if not player:
            return

        position = max(0, player.position - seconds * 1000)
        await player.seek(position)
        await interaction.response.send_message(f"Rewound **{seconds} seconds**.")

    @app_commands.command(name="forward", description="Seek forward in the current song.")
    @app_commands.guild_only()
    async def forward(
        self,
        interaction: discord.Interaction,
        seconds: app_commands.Range[int, 1, 300] = 10,
    ):
        player = await self._respond_with_player(interaction)
        if not player:
            return

        position = player.position + seconds * 1000
        if player.current.duration:
            position = min(position, int(player.current.duration))
        await player.seek(position)
        await interaction.response.send_message(f"Skipped forward **{seconds} seconds**.")

    @app_commands.command(name="replay", description="Queue the current song to play again.")
    @app_commands.guild_only()
    async def replay(self, interaction: discord.Interaction):
        player = await self._respond_with_player(interaction)
        if not player:
            return

        player.queue.insert(0, player.current)
        await interaction.response.send_message(
            f"Queued **{player.current.title}** to play again."
        )

    @app_commands.command(name="shuffle", description="Shuffle the songs in the queue.")
    @app_commands.guild_only()
    async def shuffle(self, interaction: discord.Interaction):
        player = await self._respond_with_player(interaction)
        if not player:
            return
        if not player.queue:
            await interaction.response.send_message("The queue is empty.", ephemeral=True)
            return

        tracks = list(player.queue)
        random.shuffle(tracks)
        player.queue.clear()
        player.queue.extend(tracks)
        await interaction.response.send_message(f"Shuffled **{len(tracks)}** queued songs.")

    @app_commands.command(name="filter", description="Apply or reset a music filter.")
    @app_commands.choices(effect=FILTER_CHOICES)
    @app_commands.guild_only()
    async def filter(
        self,
        interaction: discord.Interaction,
        effect: app_commands.Choice[str],
    ):
        player = await self._respond_with_player(interaction)
        if not player:
            return

        guild_id = interaction.guild.id
        if cooldown_manager.is_on_cooldown(guild_id, "filter"):
            remaining = cooldown_manager.get_remaining_time(guild_id, "filter")
            await interaction.response.send_message(
                f"Please wait {remaining:.1f}s before changing the filter again.",
                ephemeral=True,
            )
            return

        cooldown_manager.apply_cooldown(guild_id, "filter")
        if effect.value == "reset":
            await player.clear_filters()
            message = "Filters cleared."
        else:
            await FILTER_FUNCTIONS[effect.value](player)
            message = f"Applied the **{effect.name}** filter."
        await interaction.response.send_message(message)


async def setup(bot: commands.Bot):
    await bot.add_cog(PlayerControls(bot))
