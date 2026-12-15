from datetime import timedelta

from django.conf import settings
from livekit import api


def assignment_room_name(assignment_id):
    return f"prepwise-assignment-{assignment_id}"


def create_livekit_token(*, identity, room, can_publish, can_subscribe):
    token = (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_ttl(timedelta(minutes=10))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room,
                can_publish=can_publish,
                can_publish_sources=["camera"] if can_publish else [],
                can_subscribe=can_subscribe,
                can_publish_data=False,
                can_update_own_metadata=False,
            )
        )
    )
    return token.to_jwt()
