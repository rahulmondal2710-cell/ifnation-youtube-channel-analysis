L=open('script_v1.txt').read().split('\n')
ins={}
ins[21]="""N: Age fourteen. Gym class. Dodgeball. Somebody throws one at your face, and you panic, and every single ball in the gym stops in midair and thinks about it. You do the only thing you can do. You throw yourself on the floor and yell, ow, my face. The balls drop. The gym teacher says, walk it off. You've never been so happy to be bad at a sport.
N: That's the job. Every day. You're not hiding a trick up your sleeve. You're hiding the best part of you, and you're getting so good at it that some mornings, you almost can't find it yourself."""
ins[42]="""N: And then there's test nineteen. Benny's been saving it. He's drawn a little star next to it. He's wearing ski goggles, a bicycle helmet, and two life jackets, and you ask him why he needs life jackets, and he says, we don't know what's up there.
BENNY: Test nineteen. Can we fly? I made us both sign a waiver.
N: You go out behind the barn at midnight. It's eleven degrees. You take hold of the back of his jacket, and you think about the lightest thing you know. You think about the last day of school. And the ground just... lets go of you.
N: You go up past the barn roof. Up past the big oak tree. Up until Maple Hollow is a handful of lights somebody dropped in the snow. You can see the diner. You can see the bridge. You can see your own bedroom window, and it looks so small, and you think, I've been living in there my whole life, holding my breath.
N: Benny has his eyes shut the entire way. You tell him to look. He says no thank you. You tell him again. He opens one eye. And he doesn't scream. He doesn't say anything about bears. He just looks at the whole sleeping town, and he whispers.
BENNY: We should've brought soup.
N: You laugh so hard you drop six feet. He screams then. A goose passes you. It looks offended. And way down below, on the road by the bridge, you see a pair of headlights that isn't moving. It's just sitting there, with its engine running, like somebody's looking up. By the time you land, it's gone. You tell yourself it was nothing. You're very good at telling yourself things."""
ins[63]="""N: That Saturday is the Winter Fair. There's a frozen pond, and there's fried dough, and there's Riley, by herself, taking a picture of a broken carousel. It hasn't turned in twenty years. The horses have no paint left. She says her grandmother used to talk about it. She says her grandmother told her that when she was little, the horses used to jump the fence.
RILEY: I know it's silly. She gets confused. But she says it like she was there.
N: You should walk away. You know you should. Rule one. Rule two. But she looks so sad about those horses. So you lean on the rail, like it's nothing, and you let one drop of that little sun run down your arm and into the wood.
N: The lights come on. One, then ten, then all of them. The music starts, a little bit flat, and the horses start to go around. And for one turn, just one, when nobody's looking but her, a white horse on the outside lifts its head and shakes the snow out of its mane.
N: Riley doesn't take a picture. She's got the camera in her hands, and she forgets she's holding it. And she looks at the horse. And then she looks at you. And then she looks at your sleeve. Which is glowing. You put it in your pocket. She doesn't say one word. She just buys you a fried dough, and that's so much worse."""
ins[74]="""N: Behind you, you hear Agent Crane's voice. He isn't shouting. He never shouts. He says, find the boy who laughed. And the front doors open, and the men in the gray coats come in. There are twelve of them. They all walk at exactly the same speed.
N: You go over the fence. You go through the car wash. You go through the car wash again, because you got turned around. There's a gray car at the stoplight. There's a gray car at the church. There's a gray car at the other church. And every one of them has a little blue light glowing on the dashboard, and every time you're scared, it gets brighter. So you have to run for your life, and you have to be bored about it.
N: You try. You really try. You run past Mrs. Patterson's house thinking about oatmeal. And every garden gnome on her lawn turns around and points the wrong way. You didn't ask them to. The gray cars go left. You go right. You make a note to buy those gnomes a present."""
ins[105]="""N: And it isn't just you two they're looking at. All that Wednesday, the gray coats go door to door. They're so polite. They wipe their feet. They hold that little watch up to people's chests, and they say, just a quick check. They sit with the barber. They sit with the mailman. They sit with Mrs. Patterson, and when they leave, she stands in her front yard for an hour, looking at her gnomes, trying to remember what they're called.
N: You watch it from Benny's window, behind the curtain. He's counting the coats. He's writing it all down. And one of them stops on the sidewalk. He looks at your house. And then slowly, he turns his head, and he looks at Benny's house. And the light in his hand goes blue.
N: He doesn't come in. He just takes out a little notebook, and he writes down the number on the mailbox. And he puts a peppermint on top of it."""
ins[144]="""N: But nobody just walks through six doors. The first one's easy. It's got a lock, and you've got a key. It takes Benny thirty-one tries. He says that's a good number. He says that's a lucky number.
N: The second door doesn't have a lock. It has a scale. And a sign that says, authorized weight only. Riley reads it twice. She takes off her boots. She takes off her jacket with the nine pockets. She puts down two lenses, a sandwich, and a wrench nobody asks about. The door opens. It turns out they built it for people who don't carry anything.
N: The third door is dark, and it asks you a question. It's just a voice in the wall. It says, what do you miss? And you all stand there. And Benny says, I missed him. For one whole day I missed him, and I didn't even know who it was. And the door doesn't say anything back. It just opens. Like nobody's ever given it a real answer before.
N: The fourth door has a guard. He's eating a tuna melt. He looks at you. You look at him. And the tuna melt clears its throat, and says, you never call your sister. And the guard puts it down, and he says, you know what? You're right. And he goes upstairs to find a phone.
N: The fifth door is just a door. It isn't even closed. And that's the worst one. Because it means somebody wanted you to come this far. There's a chair next to it, and a little table. And on the table, there are three peppermints. One for each of you.
BENNY: Nobody eat those. I'm serious. I have a whole page about those."""
ins[163]="""N: And you'd think you'd feel like you won. You thought you'd want to yell something at him. But you know what it's like to lock up the best thing you've got because you're scared somebody'll break it. So Benny goes over, and he sits down next to him. He opens his backpack. And he hands Agent Crane a can of soup."""
out=[]
for i,l in enumerate(L,1):
    if i==144: l="N: Six doors. Forty keys. You, Benny and Riley go down, and down, and down. It gets colder. It gets quieter. You can't hear the band."
    out.append(l)
    if i in ins:
        out+=ins[i].split('\n')
        if i==144: out.append("N: And the sixth door. You can't hear your own shoes anymore. You can't hear yourself breathe. Riley puts her hand flat on the metal, and she pushes.")
s='\n'.join(out)
s=s.replace("And for the rest of the week, he eats only soup","And for the rest of the week, he eats only soup")
R=[("N: And that's when the loudspeaker crackles, and Principal Doyle comes on.","N: Monday. Lunch. Benny tells you the one about the horse and the dentist, and you laugh, out loud, right in the middle of the cafeteria. You're getting used to it. And that's when the loudspeaker crackles, and Principal Doyle comes on."),
("Come to the homecoming game on Friday","Come to the Snow Bowl on Friday"),
("N: Friday night. Homecoming. The whole town's in the stands.","N: Friday night. The Snow Bowl. It's the biggest football game of the year, and yes, it's in January, and no, nobody remembers why. The whole town's in the stands.")]
for a,b in R:
    assert a in s,a
    s=s.replace(a,b)
open('script.txt','w').write(s)
import re
w=c=0;by={}
for l in s.split('\n'):
    if ': ' in l and not l.startswith('#'):
        k,t=l.split(': ',1);w+=len(t.split());c+=len(t);by[k]=by.get(k,0)+len(t)
print(w,c,by,'min',w/185)
