# Copyright 2026 Pravanjan Roy (kingmon6996)
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

import lavalink
from decorators import ensure_voice
from cogs.comms._trackcont import TrackView
from cogs.comms._artwork import download_track_artwork
from manage import Error, Success, get_embed_color, format_duration
from cogs.functions import load_emojis

if TYPE_CHECKING:
    from manage import Bot


EMOJIS = load_emojis()


class CloseButton(discord.ui.Button):

    def __init__(self, user_id: int, parent_view: "ResponseView"):
        super().__init__(
            style=discord.ButtonStyle.secondary,
            emoji=EMOJIS.get("delete"),
            custom_id=f"close_{user_id}",
        )
        self.user_id = user_id
        self.parent_view = parent_view

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                f"Only the user who ran this command can close this.",
                ephemeral=True
            )
            return

        await interaction.response.defer()
        try:
            if self.parent_view.message:
                await self.parent_view.message.delete()
        except Exception as e:
            logging.error(f"Failed to delete message: {e}")


class ResponseView(discord.ui.LayoutView):


    def __init__(self, message: str, user_id: int):
        super().__init__()
        self.message = None

        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(content=message),
                accessory=CloseButton(user_id, self),
            ),
        )
        self.add_item(container)


class ResetCommand(commands.Cog):
    def __init__(self, bot: Bot):
        self.bot: Bot = bot

    @app_commands.command(name="reset", description="Reset the Music Player View.")
    async def reset(self, interaction: discord.Interaction):
        await interaction.response.defer()
        player = self.bot.get_player(interaction.guild.id)
        msg = await self.handle_reset_action(
            interaction, interaction.guild, interaction.user, player
        )


        view = ResponseView(msg.message if isinstance(msg, (Error, Success)) else msg, interaction.user.id)
        message = await interaction.followup.send(view=view, ephemeral=True)
        view.message = message

    async def handle_reset_action(
        self,
        interaction: discord.Interaction | commands.Context,
        guild: discord.Guild,
        user: discord.User | discord.Member,
        player: lavalink.DefaultPlayer | None,
    ) -> str:
        if not guild.voice_client:
            return Error(f"{EMOJIS.get('failure', '')} I'm not connected to any voice channel.")

        if not player or not player.current:
            return Error(f"{EMOJIS.get('alert', '')} No track is currently playing.")

        try:

            channel_id = self.bot.player_channels.get(guild.id)
            if not channel_id:
                return Error(f"{EMOJIS.get('failure', '')} Could not find the original channel.")

            channel = guild.get_channel(channel_id)
            if not channel:
                return Error(f"{EMOJIS.get('failure', '')} The original channel is no longer available.")


            old_view = getattr(self.bot, "player_views", {}).get(guild.id)
            previous_requester = (
                old_view.track_data.get("requested_by")
                if old_view and hasattr(old_view, "track_data")
                else None
            )
            if old_view:
                if hasattr(old_view, 'message') and old_view.message:
                    try:
                        await old_view.message.delete()
                    except Exception:
                        pass


            requester_id = self.bot.player_info.get(guild.id, {}).get("user_id", 0)
            requester = guild.get_member(requester_id) if requester_id else None
            requester_name = previous_requester or (requester.display_name if requester else "Unknown")
            if requester_id and not requester:
                requester_name = previous_requester or f"User #{requester_id}"
            track_data = {
                "name": player.current.title,
                "author": player.current.author,
                "uri": player.current.uri,
                "requested_by": requester_name,
                "current_duration": format_duration(player.position),
                "total_duration": format_duration(int(player.current.duration)) if player.current.duration else "LIVE",
                "position_ms": player.position,
                "duration_ms": int(player.current.duration) if player.current.duration else 0,
            }

            artwork = await download_track_artwork(player.current)
            artwork_file = discord.File(artwork, filename="artwork.png") if artwork else None

            view = TrackView(self.bot, player, guild.owner, track_data, bool(artwork_file))

            if artwork_file:
                message = await channel.send(view=view, file=artwork_file)
            else:
                message = await channel.send(view=view)

            view.message = message


            self.bot.player_views[guild.id] = view
            if view.update_task:
                view.update_task.cancel()
            view.update_task = asyncio.create_task(view.start_update_loop())

            return Success(f"{EMOJIS.get('success', '')} Player container has been reset.")
        except Exception as e:
            logging.error(f"Reset error: {e}")
            return Error(f"{EMOJIS.get('failure', '')} Failed to reset the player container.")


async def setup(bot: commands.Bot):
    await bot.add_cog(ResetCommand(bot))
